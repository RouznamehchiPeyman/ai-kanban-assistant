from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, AsyncIterator

from fastapi import FastAPI, HTTPException, Response, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ai_chat import (
    AIChatRequest,
    InvalidAIOutputError,
    generate_board_chat_response,
)
from database import Board, BoardDatabase, Card, InvalidBoardOperationError
from limits import (
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
)
from openai_client import (
    MissingOpenAIAPIKeyError,
    OpenAIRequestError,
    OpenAITimeoutError,
    check_openai,
)

database = BoardDatabase()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    database.initialize()
    yield


app = FastAPI(title="Project Management MVP", lifespan=lifespan)
STATIC_DIR = Path(__file__).parent / "static"


ColumnTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=COLUMN_TITLE_MAX_LENGTH
    ),
]
CardTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=CARD_TITLE_MAX_LENGTH
    ),
]
CardDetails = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=CARD_DETAILS_MAX_LENGTH),
]


class ColumnRenameRequest(BaseModel):
    title: ColumnTitle


class CardCreateRequest(BaseModel):
    title: CardTitle
    details: CardDetails = ""


class CardUpdateRequest(BaseModel):
    title: CardTitle
    details: CardDetails


class CardMoveRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    column_id: str = Field(alias="columnId")
    position: int | None = Field(default=None, ge=0)


def _board_for_username(username: str) -> Board:
    user = database.get_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    board = database.get_board_for_user(user.id)
    if board is None:
        raise HTTPException(status_code=404, detail="Board not found")
    return board


def _board_json(board: Board) -> dict[str, object]:
    cards: dict[str, dict[str, str]] = {}
    columns: list[dict[str, object]] = []
    for column in board.columns:
        columns.append(
            {
                "id": column.id,
                "title": column.title,
                "cardIds": [card.id for card in column.cards],
            }
        )
        for card in column.cards:
            cards[card.id] = {
                "id": card.id,
                "title": card.title,
                "details": card.details,
            }
    return {"columns": columns, "cards": cards}


def _card_json(card: Card) -> dict[str, str]:
    return {"id": card.id, "title": card.title, "details": card.details}


@app.get("/api/users/{username}/board")
def read_board(username: str) -> dict[str, object]:
    return _board_json(_board_for_username(username))


@app.patch("/api/users/{username}/board/columns/{column_id}")
def rename_board_column(
    username: str, column_id: str, request: ColumnRenameRequest
) -> dict[str, str]:
    board = _board_for_username(username)
    if not database.rename_column(board.id, column_id, request.title):
        raise HTTPException(status_code=404, detail="Column not found")
    return {"id": column_id, "title": request.title}


@app.post(
    "/api/users/{username}/board/columns/{column_id}/cards",
    status_code=status.HTTP_201_CREATED,
)
def create_board_card(
    username: str, column_id: str, request: CardCreateRequest
) -> dict[str, str]:
    board = _board_for_username(username)
    if column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Column not found")
    card = database.create_card(column_id, request.title, request.details)
    return _card_json(card)


@app.patch("/api/users/{username}/board/cards/{card_id}")
def update_board_card(
    username: str, card_id: str, request: CardUpdateRequest
) -> dict[str, str]:
    board = _board_for_username(username)
    card = database.get_card(card_id)
    if card is None or card.column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Card not found")
    updated = database.update_card(card_id, request.title, request.details)
    if updated is None:
        raise HTTPException(status_code=404, detail="Card not found")
    return _card_json(updated)


@app.patch("/api/users/{username}/board/cards/{card_id}/move")
def move_board_card(
    username: str, card_id: str, request: CardMoveRequest
) -> dict[str, str]:
    board = _board_for_username(username)
    column_ids = {column.id for column in board.columns}
    card = database.get_card(card_id)
    if card is None or card.column_id not in column_ids:
        raise HTTPException(status_code=404, detail="Card not found")
    if request.column_id not in column_ids:
        raise HTTPException(status_code=404, detail="Column not found")
    moved = database.move_card(card_id, request.column_id, request.position)
    if moved is None:
        raise HTTPException(status_code=404, detail="Card or column not found")
    return _card_json(moved)


@app.delete(
    "/api/users/{username}/board/cards/{card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_board_card(username: str, card_id: str) -> Response:
    board = _board_for_username(username)
    card = database.get_card(card_id)
    if card is None or card.column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Card not found")
    if not database.delete_card(card_id):
        raise HTTPException(status_code=404, detail="Card not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/hello")
def hello() -> dict[str, str]:
    return {"message": "Hello from FastAPI"}


@app.get("/api/ai/check")
async def openai_connectivity_check() -> dict[str, str]:
    try:
        answer = await check_openai()
    except MissingOpenAIAPIKeyError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except OpenAITimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OpenAIRequestError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"answer": answer}


@app.post("/api/users/{username}/ai/chat")
async def chat_with_board(
    username: str, request: AIChatRequest
) -> dict[str, object]:
    user = database.get_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    board = database.get_board_for_user(user.id)
    if board is None:
        raise HTTPException(status_code=404, detail="Board not found")

    history = database.get_recent_ai_messages(user.id, limit=10)
    try:
        completion = await generate_board_chat_response(
            _board_json(board),
            request.message,
            history,
        )
    except MissingOpenAIAPIKeyError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except OpenAITimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OpenAIRequestError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except InvalidAIOutputError as error:
        raise HTTPException(
            status_code=502,
            detail="The AI returned an invalid response; no changes were applied.",
        ) from error

    try:
        updated_board = database.apply_ai_chat_result(
            user.id,
            board.id,
            completion.board_update or [],
            request.message,
            completion.message,
        )
    except InvalidBoardOperationError as error:
        raise HTTPException(
            status_code=502,
            detail=f"{error} No changes were applied.",
        ) from error

    return {
        "message": completion.message,
        "board": _board_json(updated_board),
    }


@app.get("/api/users/{username}/ai/chat")
def read_ai_chat_history(username: str) -> dict[str, list[dict[str, str]]]:
    user = database.get_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    messages = database.get_ai_chat_history(user.id)
    return {
        "messages": [
            {"role": message.role, "content": message.content}
            for message in messages
        ]
    }


@app.delete(
    "/api/users/{username}/ai/chat/history",
    status_code=status.HTTP_204_NO_CONTENT,
)
def clear_ai_chat_history(username: str) -> Response:
    user = database.get_user_by_username(username)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    database.clear_ai_chat_history(user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
