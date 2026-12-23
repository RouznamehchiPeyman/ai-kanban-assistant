import json
from typing import Annotated, Any, Literal

from openai.types.responses import ResponseTextConfigParam
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from database import AIChatMessage
from limits import (
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    CHAT_MESSAGE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
)
from openai_client import create_openai_response

BOARD_CHAT_INSTRUCTIONS = (
    "You are a project-board assistant. Return a short message. Use only IDs in "
    "the supplied board and return board_update operations only when the user "
    "asks for board changes. If no change is requested, set board_update to null. "
    "For create_card, move_card, and rename_column, set column_id to the exact ID "
    "paired with the requested column title in column_reference. Never use a "
    "column title, column array index, or card position as column_id. The "
    "position field is only a zero-based card position within the target column; "
    "use null to append. Set fields that do not apply to an operation to null. "
    "Never add or remove columns. Keep card titles within "
    f"{CARD_TITLE_MAX_LENGTH} characters, card details within "
    f"{CARD_DETAILS_MAX_LENGTH} characters, and column titles within "
    f"{COLUMN_TITLE_MAX_LENGTH} characters."
)


def _operation_schema(
    operation_type: str, **fields: dict[str, object]
) -> dict[str, object]:
    """Describe one operation; fields it does not use must be null."""
    properties: dict[str, object] = {
        "type": {"type": "string", "enum": [operation_type]},
        "card_id": {"type": "null"},
        "column_id": {"type": "null"},
        "title": {"type": "null"},
        "details": {"type": "null"},
        "position": {"type": "null"},
        **fields,
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


def _board_chat_text_format(
    column_reference: list[dict[str, str]],
) -> ResponseTextConfigParam:
    text: dict[str, object] = {"type": "string"}
    column_id: dict[str, object] = {
        "type": "string",
        "enum": [column["column_id"] for column in column_reference],
        "description": (
            "Choose the exact column_id for the requested column_title. Never use "
            "the column's array index or card position. Available ID/title pairs: "
            f"{json.dumps(column_reference, ensure_ascii=False)}"
        ),
    }
    position: dict[str, object] = {
        "type": ["integer", "null"],
        "description": (
            "Zero-based card position within the target column, "
            "not a column index. Use null to append."
        ),
    }
    operations = [
        _operation_schema("create_card", column_id=column_id, title=text, details=text),
        _operation_schema("edit_card", card_id=text, title=text, details=text),
        _operation_schema(
            "move_card", card_id=text, column_id=column_id, position=position
        ),
        _operation_schema("delete_card", card_id=text),
        _operation_schema("rename_column", column_id=column_id, title=text),
    ]
    response_schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "message": {"type": "string"},
            "board_update": {
                "type": ["array", "null"],
                "items": {"anyOf": operations},
            },
        },
        "required": ["message", "board_update"],
    }
    return {
        "format": {
            "type": "json_schema",
            "name": "kanban_board_chat",
            "strict": True,
            "schema": response_schema,
        }
    }


TrimmedText = Annotated[str, StringConstraints(strip_whitespace=True)]

REQUIRED_FIELDS = {
    "create_card": {"column_id", "title", "details"},
    "edit_card": {"card_id", "title", "details"},
    "move_card": {"card_id", "column_id"},
    "delete_card": {"card_id"},
    "rename_column": {"column_id", "title"},
}


class AIChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    message: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=CHAT_MESSAGE_MAX_LENGTH
        ),
    ]


class BoardOperation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal[
        "create_card",
        "edit_card",
        "move_card",
        "delete_card",
        "rename_column",
    ]
    card_id: str | None = None
    column_id: str | None = None
    title: TrimmedText | None = None
    details: TrimmedText | None = None
    position: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_operation_fields(self) -> "BoardOperation":
        required_fields = REQUIRED_FIELDS[self.type]
        optional_fields = {"position"} if self.type == "move_card" else set()
        for field, value in self.model_dump(exclude={"type"}).items():
            if field in required_fields:
                if value is None or (field != "details" and not value.strip()):
                    raise ValueError(f"{self.type} requires {field}.")
            elif value is not None and field not in optional_fields:
                raise ValueError(f"{self.type} does not accept {field}.")
        title_max_length = (
            COLUMN_TITLE_MAX_LENGTH
            if self.type == "rename_column"
            else CARD_TITLE_MAX_LENGTH
        )
        if self.title is not None and len(self.title) > title_max_length:
            raise ValueError(f"{self.type} title is too long.")
        if self.details is not None and len(self.details) > CARD_DETAILS_MAX_LENGTH:
            raise ValueError(f"{self.type} details are too long.")
        return self


class AIChatCompletion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    board_update: list[BoardOperation] | None = None


class InvalidAIOutputError(ValueError):
    pass


async def generate_board_chat_response(
    board: dict[str, Any],
    message: str,
    history: list[AIChatMessage],
) -> AIChatCompletion:
    column_reference = [
        {"column_id": column["id"], "column_title": column["title"]}
        for column in board["columns"]
    ]
    prompt = json.dumps(
        {
            "board": board,
            "column_reference": column_reference,
            "conversation_history": [
                {"role": item.role, "content": item.content} for item in history
            ],
            "message": message,
        },
        ensure_ascii=False,
    )
    output = await create_openai_response(
        input=prompt,
        instructions=BOARD_CHAT_INSTRUCTIONS,
        text=_board_chat_text_format(column_reference),
    )
    try:
        return AIChatCompletion.model_validate_json(output)
    except ValidationError as error:
        raise InvalidAIOutputError(
            "OpenAI returned an invalid structured response."
        ) from error
