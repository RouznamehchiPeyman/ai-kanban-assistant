import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

import app as app_module
import openai_client
from app import app, database
from database import Board, User
from limits import AI_REQUEST_WINDOW_SECONDS, AI_REQUESTS_PER_WINDOW
from rate_limit import RateLimiter

PASSWORD = "correct horse battery"


@pytest.fixture
def anonymous_client(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setattr(database, "path", tmp_path / "kanban.sqlite3")
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setattr(
        app_module,
        "ai_rate_limiter",
        RateLimiter(AI_REQUESTS_PER_WINDOW, AI_REQUEST_WINDOW_SECONDS),
    )
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient) -> TestClient:
    assert sign_up(anonymous_client, "user").status_code == 201
    return anonymous_client


@pytest.fixture
def user(client: TestClient) -> User:
    user = database.get_user_by_username("user")
    assert user is not None
    return user


@pytest.fixture
def board_url(client: TestClient) -> str:
    boards = client.get("/api/boards").json()["boards"]
    return f"/api/boards/{boards[0]['id']}"


def sign_up(client: TestClient, username: str, password: str = PASSWORD) -> Response:
    return client.post(
        "/api/auth/signup", json={"username": username, "password": password}
    )


def first_board(user_id: str) -> Board:
    board = database.get_board(database.list_boards(user_id)[0].id)
    assert board is not None
    return board


def structured_response(
    message: str, operations: list[dict[str, object]] | None = None
) -> str:
    return json.dumps({"message": message, "board_update": operations})


def mock_openai(monkeypatch: pytest.MonkeyPatch, *results: str | Exception) -> Mock:
    """Replace the OpenAI client; each call returns or raises the next result."""
    mocked_client = Mock()
    mocked_client.responses.create = AsyncMock(
        side_effect=[
            result
            if isinstance(result, Exception)
            else SimpleNamespace(output_text=result)
            for result in results
        ]
    )
    mocked_client.close = AsyncMock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", Mock(return_value=mocked_client))
    return mocked_client
