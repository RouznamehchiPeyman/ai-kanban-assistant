import json
from typing import Literal

from openai.types.responses import ResponseTextConfigParam
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from database import AIChatMessage
from openai_client import create_openai_response

BOARD_CHAT_INSTRUCTIONS = (
    "You are a project-board assistant. Return a short message. Use only IDs in "
    "the supplied board and return board_update operations only when the user "
    "asks for board changes. If no change is requested, set board_update to null. "
    "Set fields that do not apply to an operation to null. Never add or remove "
    "columns."
)

def _operation_schema(
    operation_type: str,
    string_fields: set[str],
    *,
    position_optional: bool = False,
) -> dict[str, object]:
    properties: dict[str, object] = {
        "type": {"type": "string", "enum": [operation_type]},
        **{
            field: {"type": "string" if field in string_fields else "null"}
            for field in ("card_id", "column_id", "title", "details")
        },
        "position": {
            "type": ["integer", "null"] if position_optional else "null"
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": [
            "type",
            "card_id",
            "column_id",
            "title",
            "details",
            "position",
        ],
    }


BOARD_UPDATE_SCHEMA: dict[str, object] = {
    "type": ["array", "null"],
    "items": {
        "anyOf": [
            _operation_schema("create_card", {"column_id", "title", "details"}),
            _operation_schema("edit_card", {"card_id", "title", "details"}),
            _operation_schema(
                "move_card",
                {"card_id", "column_id"},
                position_optional=True,
            ),
            _operation_schema("delete_card", {"card_id"}),
            _operation_schema("rename_column", {"column_id", "title"}),
        ]
    },
}

BOARD_CHAT_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "message": {"type": "string"},
        "board_update": BOARD_UPDATE_SCHEMA,
    },
    "required": ["message", "board_update"],
}

BOARD_CHAT_TEXT_FORMAT: ResponseTextConfigParam = {
    "format": {
        "type": "json_schema",
        "name": "kanban_board_chat",
        "strict": True,
        "schema": BOARD_CHAT_RESPONSE_SCHEMA,
    }
}


class AIChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    message: str = Field(min_length=1)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("Message must not be blank.")
        return message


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
    title: str | None = None
    details: str | None = None
    position: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_operation_fields(self) -> "BoardOperation":
        required_fields = {
            "create_card": {"column_id", "title", "details"},
            "edit_card": {"card_id", "title", "details"},
            "move_card": {"card_id", "column_id"},
            "delete_card": {"card_id"},
            "rename_column": {"column_id", "title"},
        }
        allowed_fields = {
            **required_fields,
            "move_card": {"card_id", "column_id", "position"},
        }
        values = {
            "card_id": self.card_id,
            "column_id": self.column_id,
            "title": self.title,
            "details": self.details,
            "position": self.position,
        }
        for field in required_fields[self.type]:
            value = values[field]
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"{self.type} requires {field}.")
        for field, value in values.items():
            if field not in allowed_fields[self.type] and value is not None:
                raise ValueError(f"{self.type} does not accept {field}.")
        return self


class AIChatCompletion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    message: str = Field(min_length=1, max_length=500)
    board_update: list[BoardOperation] | None = None

    @field_validator("message")
    @classmethod
    def response_message_must_not_be_blank(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("Response message must not be blank.")
        return message


class InvalidAIOutputError(ValueError):
    pass


async def generate_board_chat_response(
    board: dict[str, object],
    message: str,
    history: list[AIChatMessage],
) -> AIChatCompletion:
    prompt = json.dumps(
        {
            "board": board,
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
        text=BOARD_CHAT_TEXT_FORMAT,
    )
    try:
        return AIChatCompletion.model_validate_json(output)
    except ValidationError as error:
        raise InvalidAIOutputError(
            "OpenAI returned an invalid structured response."
        ) from error
