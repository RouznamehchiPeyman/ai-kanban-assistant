from contextlib import asynccontextmanager
import math
from pathlib import Path
from typing import Annotated, Any, AsyncIterator

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ai_chat import (
    AIChatRequest,
    InvalidAIOutputError,
    generate_board_chat_response,
)
from auth import (
    hash_password,
    new_session_token,
    session_token_hash,
    verify_password,
)
from database import (
    SESSION_LIFETIME_DAYS,
    Board,
    BoardDatabase,
    Card,
    InvalidBoardOperationError,
    User,
)
from limits import (
    AI_REQUEST_WINDOW_SECONDS,
    AI_REQUESTS_PER_WINDOW,
    BOARD_TITLE_MAX_LENGTH,
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
    USERNAME_PATTERN,
)
from openai_client import (
    MissingOpenAIAPIKeyError,
    OpenAIRequestError,
    OpenAITimeoutError,
    check_openai,
)
from rate_limit import RateLimiter

database = BoardDatabase()
ai_rate_limiter = RateLimiter(AI_REQUESTS_PER_WINDOW, AI_REQUEST_WINDOW_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    database.initialize()
    yield


app = FastAPI(title="Project Management MVP", lifespan=lifespan)
STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE = "kanban_session"
FIELD_LABELS = {
    "title": "Title",
    "details": "Details",
    "message": "Message",
    "username": "Username",
    "password": "Password",
    "columnId": "Column",
    "position": "Position",
}


def _validation_message(error: dict[str, Any]) -> str:
    label = FIELD_LABELS.get(error["loc"][-1])
    if label is None:
        return f"The request is not valid: {error['msg']}."
    context = error.get("ctx", {})
    if error["type"] == "string_too_long":
        return f"{label} must be at most {context['max_length']} characters."
    if error["type"] == "string_too_short":
        if context["min_length"] == 1:
            return f"{label} cannot be empty."
        return f"{label} must be at least {context['min_length']} characters."
    if error["type"] == "string_pattern_mismatch":
        return f"{label} can only use letters, numbers, dots, dashes, and underscores."
    if error["type"] == "missing":
        return f"{label} is required."
    return f"{label}: {error['msg']}."


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    _: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422, content={"detail": _validation_message(exc.errors()[0])}
    )


BoardTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=BOARD_TITLE_MAX_LENGTH
    ),
]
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


class SignUpRequest(BaseModel):
    username: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=USERNAME_MIN_LENGTH,
            max_length=USERNAME_MAX_LENGTH,
            pattern=USERNAME_PATTERN,
        ),
    ]
    password: Annotated[
        str,
        StringConstraints(
            min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
        ),
    ]


class LoginRequest(BaseModel):
    username: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=USERNAME_MAX_LENGTH),
    ]
    password: Annotated[str, StringConstraints(max_length=PASSWORD_MAX_LENGTH)]


class BoardTitleRequest(BaseModel):
    title: BoardTitle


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


def current_user(
    kanban_session: Annotated[str | None, Cookie()] = None,
) -> User:
    user = (
        database.get_session_user(session_token_hash(kanban_session))
        if kanban_session
        else None
    )
    if user is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "Your session has ended. Please sign in again."
                if kanban_session
                else "Please sign in."
            ),
        )
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def _user_board(user: User, board_id: str) -> Board:
    board = database.get_user_board(user.id, board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="Board not found.")
    return board


def _check_ai_rate_limit(user: User) -> None:
    wait = ai_rate_limiter.check(user.id)
    if wait:
        seconds = math.ceil(wait)
        unit = "second" if seconds == 1 else "seconds"
        raise HTTPException(
            status_code=429,
            detail=(
                f"Too many AI requests. Please wait {seconds} {unit} "
                "and try again."
            ),
            headers={"Retry-After": str(seconds)},
        )


def _start_session(response: Response, user: User) -> dict[str, str]:
    token = new_session_token()
    database.create_session(user.id, session_token_hash(token))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_LIFETIME_DAYS * 24 * 60 * 60,
        httponly=True,
        samesite="strict",
    )
    return {"username": user.username}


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
    return {"id": board.id, "title": board.title, "columns": columns, "cards": cards}


def _card_json(card: Card) -> dict[str, str]:
    return {"id": card.id, "title": card.title, "details": card.details}


@app.post("/api/auth/signup", status_code=status.HTTP_201_CREATED)
def sign_up(request: SignUpRequest, response: Response) -> dict[str, str]:
    user = database.create_user(request.username, hash_password(request.password))
    if user is None:
        raise HTTPException(status_code=409, detail="That username is already taken.")
    return _start_session(response, user)


@app.post("/api/auth/login")
def log_in(request: LoginRequest, response: Response) -> dict[str, str]:
    record = database.get_user_with_password_hash(request.username)
    if record is None or not verify_password(request.password, record[1]):
        raise HTTPException(
            status_code=401, detail="Incorrect username or password."
        )
    return _start_session(response, record[0])


@app.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(kanban_session: Annotated[str | None, Cookie()] = None) -> Response:
    if kanban_session:
        database.delete_session(session_token_hash(kanban_session))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")
    return response


@app.get("/api/auth/me")
def read_current_user(user: CurrentUser) -> dict[str, str]:
    return {"username": user.username}


@app.get("/api/boards")
def list_boards(user: CurrentUser) -> dict[str, list[dict[str, str]]]:
    return {
        "boards": [
            {"id": board.id, "title": board.title}
            for board in database.list_boards(user.id)
        ]
    }


@app.post("/api/boards", status_code=status.HTTP_201_CREATED)
def create_board(user: CurrentUser, request: BoardTitleRequest) -> dict[str, str]:
    board = database.create_board(user.id, request.title)
    return {"id": board.id, "title": board.title}


@app.patch("/api/boards/{board_id}")
def rename_board(
    user: CurrentUser, board_id: str, request: BoardTitleRequest
) -> dict[str, str]:
    if not database.rename_board(user.id, board_id, request.title):
        raise HTTPException(status_code=404, detail="Board not found.")
    return {"id": board_id, "title": request.title}


@app.delete("/api/boards/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_board(user: CurrentUser, board_id: str) -> Response:
    _user_board(user, board_id)
    if not database.delete_board(user.id, board_id):
        raise HTTPException(
            status_code=409, detail="You cannot delete your only board."
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/boards/{board_id}")
def read_board(user: CurrentUser, board_id: str) -> dict[str, object]:
    return _board_json(_user_board(user, board_id))


@app.patch("/api/boards/{board_id}/columns/{column_id}")
def rename_board_column(
    user: CurrentUser, board_id: str, column_id: str, request: ColumnRenameRequest
) -> dict[str, str]:
    board = _user_board(user, board_id)
    if not database.rename_column(board.id, column_id, request.title):
        raise HTTPException(status_code=404, detail="Column not found.")
    return {"id": column_id, "title": request.title}


@app.post(
    "/api/boards/{board_id}/columns/{column_id}/cards",
    status_code=status.HTTP_201_CREATED,
)
def create_board_card(
    user: CurrentUser, board_id: str, column_id: str, request: CardCreateRequest
) -> dict[str, str]:
    board = _user_board(user, board_id)
    if column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Column not found.")
    card = database.create_card(column_id, request.title, request.details)
    return _card_json(card)


@app.patch("/api/boards/{board_id}/cards/{card_id}")
def update_board_card(
    user: CurrentUser, board_id: str, card_id: str, request: CardUpdateRequest
) -> dict[str, str]:
    board = _user_board(user, board_id)
    card = database.get_card(card_id)
    if card is None or card.column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Card not found.")
    updated = database.update_card(card_id, request.title, request.details)
    if updated is None:
        raise HTTPException(status_code=404, detail="Card not found.")
    return _card_json(updated)


@app.patch("/api/boards/{board_id}/cards/{card_id}/move")
def move_board_card(
    user: CurrentUser, board_id: str, card_id: str, request: CardMoveRequest
) -> dict[str, str]:
    board = _user_board(user, board_id)
    column_ids = {column.id for column in board.columns}
    card = database.get_card(card_id)
    if card is None or card.column_id not in column_ids:
        raise HTTPException(status_code=404, detail="Card not found.")
    if request.column_id not in column_ids:
        raise HTTPException(status_code=404, detail="Column not found.")
    moved = database.move_card(card_id, request.column_id, request.position)
    if moved is None:
        raise HTTPException(status_code=404, detail="Card or column not found.")
    return _card_json(moved)


@app.delete(
    "/api/boards/{board_id}/cards/{card_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_board_card(user: CurrentUser, board_id: str, card_id: str) -> Response:
    board = _user_board(user, board_id)
    card = database.get_card(card_id)
    if card is None or card.column_id not in {column.id for column in board.columns}:
        raise HTTPException(status_code=404, detail="Card not found.")
    if not database.delete_card(card_id):
        raise HTTPException(status_code=404, detail="Card not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/ai/check")
async def openai_connectivity_check(user: CurrentUser) -> dict[str, str]:
    _check_ai_rate_limit(user)
    try:
        answer = await check_openai()
    except MissingOpenAIAPIKeyError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except OpenAITimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OpenAIRequestError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"answer": answer}


@app.post("/api/boards/{board_id}/ai/chat")
async def chat_with_board(
    user: CurrentUser, board_id: str, request: AIChatRequest
) -> dict[str, object]:
    board = _user_board(user, board_id)
    _check_ai_rate_limit(user)

    history = database.get_recent_ai_messages(board.id, limit=10)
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
            detail=(
                "The AI returned a response the app could not use. "
                "No changes were applied. Please try again."
            ),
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


@app.get("/api/boards/{board_id}/ai/chat")
def read_ai_chat_history(
    user: CurrentUser, board_id: str
) -> dict[str, list[dict[str, str]]]:
    messages = database.get_ai_chat_history(_user_board(user, board_id).id)
    return {
        "messages": [
            {"role": message.role, "content": message.content}
            for message in messages
        ]
    }


@app.delete(
    "/api/boards/{board_id}/ai/chat/history",
    status_code=status.HTTP_204_NO_CONTENT,
)
def clear_ai_chat_history(user: CurrentUser, board_id: str) -> Response:
    database.clear_ai_chat_history(_user_board(user, board_id).id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


app.mount(
    "/", StaticFiles(directory=STATIC_DIR, html=True, check_dir=False), name="static"
)
