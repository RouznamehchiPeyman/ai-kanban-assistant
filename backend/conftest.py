import pytest
from fastapi.testclient import TestClient

import app as app_module
from app import app, database
from database import Board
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
    response = anonymous_client.post(
        "/api/auth/signup", json={"username": "user", "password": PASSWORD}
    )
    assert response.status_code == 201
    return anonymous_client


@pytest.fixture
def board_url(client: TestClient) -> str:
    boards = client.get("/api/boards").json()["boards"]
    return f"/api/boards/{boards[0]['id']}"


def first_board(user_id: str) -> Board:
    board = database.get_board(database.list_boards(user_id)[0].id)
    assert board is not None
    return board
