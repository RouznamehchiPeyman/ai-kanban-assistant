import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

import limits
import openai_client
import rate_limit
from conftest import PASSWORD
from rate_limit import RateLimiter

FRONTEND_LIMITS = Path(__file__).parent.parent / "frontend" / "src" / "lib" / "limits.ts"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    monkeypatch.setattr(rate_limit.time, "monotonic", fake)
    return fake


def _mock_openai(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mocked_client = Mock()
    mocked_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(
            output_text=json.dumps({"message": "Okay.", "board_update": None})
        )
    )
    mocked_client.close = AsyncMock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", Mock(return_value=mocked_client))
    return mocked_client


def test_rate_limiter_blocks_extra_calls_until_the_window_passes(
    clock: FakeClock,
) -> None:
    limiter = RateLimiter(limit=2, window_seconds=60)

    assert limiter.check("alice") == 0
    clock.now += 10
    assert limiter.check("alice") == 0
    assert limiter.check("alice") == 50
    assert limiter.check("bob") == 0

    clock.now += 50
    assert limiter.check("alice") == 0
    assert limiter.check("alice") == 10
    clock.now += 10
    assert limiter.check("alice") == 0


def test_ai_chat_is_rate_limited_per_user(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    board_url: str,
    clock: FakeClock,
) -> None:
    mocked_client = _mock_openai(monkeypatch)
    for _ in range(limits.AI_REQUESTS_PER_WINDOW):
        assert client.post(
            f"{board_url}/ai/chat", json={"message": "Hello"}
        ).status_code == 200
    history_before = client.get(f"{board_url}/ai/chat").json()

    clock.now += 15
    limited = client.post(f"{board_url}/ai/chat", json={"message": "One more"})

    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "45"
    assert limited.json() == {
        "detail": "Too many AI requests. Please wait 45 seconds and try again."
    }
    assert client.get("/api/ai/check").status_code == 429
    assert mocked_client.responses.create.await_count == limits.AI_REQUESTS_PER_WINDOW
    assert client.get(f"{board_url}/ai/chat").json() == history_before

    client.post(
        "/api/auth/signup", json={"username": "another", "password": PASSWORD}
    )
    another_board = client.get("/api/boards").json()["boards"][0]["id"]
    assert client.post(
        f"/api/boards/{another_board}/ai/chat", json={"message": "Hello"}
    ).status_code == 200

    client.post("/api/auth/login", json={"username": "user", "password": PASSWORD})
    clock.now += 45
    assert client.post(
        f"{board_url}/ai/chat", json={"message": "After the wait"}
    ).status_code == 200


def test_rejected_chat_requests_do_not_use_the_rate_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    board_url: str,
    clock: FakeClock,
) -> None:
    _mock_openai(monkeypatch)
    for _ in range(limits.AI_REQUESTS_PER_WINDOW + 1):
        assert client.post(
            "/api/boards/missing/ai/chat", json={"message": "Hello"}
        ).status_code == 404
        assert client.post(
            f"{board_url}/ai/chat", json={"message": "   "}
        ).status_code == 422

    assert client.post(
        f"{board_url}/ai/chat", json={"message": "Hello"}
    ).status_code == 200


def test_rate_limit_message_uses_singular_second(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    board_url: str,
    clock: FakeClock,
) -> None:
    _mock_openai(monkeypatch)
    for _ in range(limits.AI_REQUESTS_PER_WINDOW):
        client.post(f"{board_url}/ai/chat", json={"message": "Hello"})
    clock.now += limits.AI_REQUEST_WINDOW_SECONDS - 0.5

    response = client.post(f"{board_url}/ai/chat", json={"message": "Hello"})

    assert response.json() == {
        "detail": "Too many AI requests. Please wait 1 second and try again."
    }


def _card_url(client: TestClient, board_url: str) -> tuple[str, str]:
    board = client.get(board_url).json()
    column_id = board["columns"][0]["id"]
    return (
        f"{board_url}/columns/{column_id}/cards",
        f"{board_url}/cards/{board['columns'][0]['cardIds'][0]}",
    )


@pytest.mark.parametrize(
    "target, body, message",
    [
        (
            "card",
            {"title": "t" * (limits.CARD_TITLE_MAX_LENGTH + 1)},
            f"Title must be at most {limits.CARD_TITLE_MAX_LENGTH} characters.",
        ),
        (
            "card",
            {"title": "Valid", "details": "d" * (limits.CARD_DETAILS_MAX_LENGTH + 1)},
            f"Details must be at most {limits.CARD_DETAILS_MAX_LENGTH} characters.",
        ),
        ("card", {"title": "   "}, "Title cannot be empty."),
        ("card", {}, "Title is required."),
        (
            "column",
            {"title": "c" * (limits.COLUMN_TITLE_MAX_LENGTH + 1)},
            f"Title must be at most {limits.COLUMN_TITLE_MAX_LENGTH} characters.",
        ),
        (
            "board",
            {"title": "b" * (limits.BOARD_TITLE_MAX_LENGTH + 1)},
            f"Title must be at most {limits.BOARD_TITLE_MAX_LENGTH} characters.",
        ),
        (
            "chat",
            {"message": "m" * (limits.CHAT_MESSAGE_MAX_LENGTH + 1)},
            f"Message must be at most {limits.CHAT_MESSAGE_MAX_LENGTH} characters.",
        ),
        ("chat", {"message": " "}, "Message cannot be empty."),
        (
            "chat",
            {"message": "Hi", "board": {}},
            "The request is not valid: Extra inputs are not permitted.",
        ),
        (
            "move",
            {"columnId": "any", "position": -1},
            "Position: Input should be greater than or equal to 0.",
        ),
    ],
)
def test_validation_errors_are_readable_sentences(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    board_url: str,
    target: str,
    body: dict[str, object],
    message: str,
) -> None:
    mocked_client = _mock_openai(monkeypatch)
    cards_url, card_url = _card_url(client, board_url)
    board = client.get(board_url).json()
    method, url = {
        "card": ("POST", cards_url),
        "column": ("PATCH", f"{board_url}/columns/{board['columns'][0]['id']}"),
        "board": ("POST", "/api/boards"),
        "chat": ("POST", f"{board_url}/ai/chat"),
        "move": ("PATCH", f"{card_url}/move"),
    }[target]

    response = client.request(method, url, json=body)

    assert response.status_code == 422
    assert response.json() == {"detail": message}
    mocked_client.responses.create.assert_not_called()


@pytest.mark.parametrize(
    "username, password, message",
    [
        (
            "ab",
            PASSWORD,
            f"Username must be at least {limits.USERNAME_MIN_LENGTH} characters.",
        ),
        (
            "u" * (limits.USERNAME_MAX_LENGTH + 1),
            PASSWORD,
            f"Username must be at most {limits.USERNAME_MAX_LENGTH} characters.",
        ),
        (
            "bad name!",
            PASSWORD,
            "Username can only use letters, numbers, dots, dashes, and underscores.",
        ),
        (
            "alice",
            "short",
            f"Password must be at least {limits.PASSWORD_MIN_LENGTH} characters.",
        ),
        (
            "alice",
            "p" * (limits.PASSWORD_MAX_LENGTH + 1),
            f"Password must be at most {limits.PASSWORD_MAX_LENGTH} characters.",
        ),
    ],
)
def test_sign_up_validation_errors_are_readable(
    anonymous_client: TestClient, username: str, password: str, message: str
) -> None:
    response = anonymous_client.post(
        "/api/auth/signup", json={"username": username, "password": password}
    )

    assert response.status_code == 422
    assert response.json() == {"detail": message}


def test_malformed_json_gets_a_readable_message(client: TestClient) -> None:
    response = client.post(
        "/api/boards",
        content="{not json",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "The request is not valid: JSON decode error."}


def test_frontend_limits_match_the_backend() -> None:
    frontend = dict(
        re.findall(r"export const (\w+) = (\d+);", FRONTEND_LIMITS.read_text())
    )
    backend = {
        name: value
        for name, value in vars(limits).items()
        if name.endswith("_LENGTH")
    }

    assert {name: int(value) for name, value in frontend.items()} == backend
