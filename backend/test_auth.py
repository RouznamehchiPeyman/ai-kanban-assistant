import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

import openai_client
from app import SESSION_COOKIE, database
from auth import hash_password, session_token_hash, verify_password
from conftest import PASSWORD
from limits import PASSWORD_MAX_LENGTH, USERNAME_MAX_LENGTH


def _sign_up(client: TestClient, username: str, password: str = PASSWORD):
    return client.post(
        "/api/auth/signup", json={"username": username, "password": password}
    )


def _log_in(client: TestClient, username: str, password: str = PASSWORD):
    return client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )


def test_password_hashes_are_salted_and_verifiable() -> None:
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)

    assert PASSWORD not in first
    assert first.startswith("scrypt$")
    assert first != second
    assert verify_password(PASSWORD, first)
    assert not verify_password("wrong password", first)


def test_sign_up_starts_an_http_only_session_and_stores_only_a_hash(
    anonymous_client: TestClient,
) -> None:
    response = _sign_up(anonymous_client, "  alice  ")

    assert response.status_code == 201
    assert response.json() == {"username": "alice"}
    cookie = response.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=604800" in cookie
    assert anonymous_client.get("/api/auth/me").json() == {"username": "alice"}

    record = database.get_user_with_password_hash("alice")
    assert record is not None
    assert PASSWORD not in record[1]
    assert verify_password(PASSWORD, record[1])
    token = anonymous_client.cookies[SESSION_COOKIE]
    with database._connection() as connection:
        stored_tokens = [
            row[0] for row in connection.execute("SELECT token_hash FROM sessions")
        ]
    assert stored_tokens == [session_token_hash(token)]


def test_sign_up_rejects_a_taken_username(anonymous_client: TestClient) -> None:
    assert _sign_up(anonymous_client, "alice").status_code == 201

    response = _sign_up(anonymous_client, "alice", "another password")

    assert response.status_code == 409
    assert response.json() == {"detail": "That username is already taken."}
    assert _log_in(anonymous_client, "alice").status_code == 200


@pytest.mark.parametrize(
    "username, password",
    [
        ("ab", PASSWORD),
        ("u" * (USERNAME_MAX_LENGTH + 1), PASSWORD),
        ("has space", PASSWORD),
        ("alice", "short"),
        ("alice", "p" * (PASSWORD_MAX_LENGTH + 1)),
    ],
)
def test_sign_up_validates_username_and_password(
    anonymous_client: TestClient, username: str, password: str
) -> None:
    assert _sign_up(anonymous_client, username, password).status_code == 422
    assert database.get_user_by_username(username.strip()) is None


def test_log_in_rejects_wrong_credentials_with_one_message(
    anonymous_client: TestClient,
) -> None:
    assert _sign_up(anonymous_client, "alice").status_code == 201
    anonymous_client.cookies.clear()

    for username, password in (("alice", "wrong password"), ("nobody", PASSWORD)):
        response = _log_in(anonymous_client, username, password)
        assert response.status_code == 401
        assert response.json() == {"detail": "Incorrect username or password."}
        assert "set-cookie" not in response.headers

    response = _log_in(anonymous_client, "alice")
    assert response.status_code == 200
    assert response.json() == {"username": "alice"}
    assert anonymous_client.get("/api/boards").status_code == 200


def test_log_out_ends_the_session(client: TestClient) -> None:
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert SESSION_COOKIE not in client.cookies
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/boards").status_code == 401


def test_expired_session_is_rejected(client: TestClient) -> None:
    with database._connection() as connection:
        connection.execute(
            "UPDATE sessions SET created_at = datetime('now', '-8 days')"
        )

    response = client.get("/api/boards")

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Your session has ended. Please sign in again."
    }


@pytest.mark.parametrize(
    "method, url, body",
    [
        ("GET", "/api/auth/me", None),
        ("GET", "/api/boards", None),
        ("POST", "/api/boards", {"title": "Title"}),
        ("GET", "/api/boards/any", None),
        ("PATCH", "/api/boards/any", {"title": "Title"}),
        ("DELETE", "/api/boards/any", None),
        ("PATCH", "/api/boards/any/columns/any", {"title": "Title"}),
        ("POST", "/api/boards/any/columns/any/cards", {"title": "Title"}),
        ("PATCH", "/api/boards/any/cards/any", {"title": "Title", "details": ""}),
        ("PATCH", "/api/boards/any/cards/any/move", {"columnId": "any"}),
        ("DELETE", "/api/boards/any/cards/any", None),
        ("GET", "/api/ai/check", None),
        ("GET", "/api/boards/any/ai/chat", None),
        ("POST", "/api/boards/any/ai/chat", {"message": "Hello"}),
        ("DELETE", "/api/boards/any/ai/chat/history", None),
    ],
)
def test_protected_routes_require_a_session(
    anonymous_client: TestClient, method: str, url: str, body: object
) -> None:
    response = anonymous_client.request(method, url, json=body)

    assert response.status_code == 401
    assert response.json() == {"detail": "Please sign in."}

    anonymous_client.cookies.set(SESSION_COOKIE, "forged-token")
    response = anonymous_client.request(method, url, json=body)

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Your session has ended. Please sign in again."
    }


def test_signing_up_claims_a_legacy_passwordless_account(
    anonymous_client: TestClient,
) -> None:
    with database._connection() as connection:
        connection.execute(
            "INSERT INTO users (id, username) VALUES ('legacy-id', 'legacy')"
        )
        legacy_board_id = database._insert_board(connection, "legacy-id", "Old")
    assert _log_in(anonymous_client, "legacy").status_code == 401

    assert _sign_up(anonymous_client, "legacy").status_code == 201

    assert anonymous_client.get("/api/boards").json() == {
        "boards": [{"id": legacy_board_id, "title": "Old"}]
    }


def test_ai_chat_history_is_private_to_each_user(
    anonymous_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mocked_client = Mock()
    mocked_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(
            output_text=json.dumps({"message": "Hi Alice.", "board_update": None})
        )
    )
    mocked_client.close = AsyncMock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", Mock(return_value=mocked_client))
    assert _sign_up(anonymous_client, "alice").status_code == 201
    board_id = anonymous_client.get("/api/boards").json()["boards"][0]["id"]
    assert anonymous_client.post(
        f"/api/boards/{board_id}/ai/chat", json={"message": "Hello"}
    ).status_code == 200

    assert _sign_up(anonymous_client, "bob").status_code == 201
    bob_board_id = anonymous_client.get("/api/boards").json()["boards"][0]["id"]
    assert anonymous_client.get(f"/api/boards/{bob_board_id}/ai/chat").json() == {
        "messages": []
    }
    alice_chat = f"/api/boards/{board_id}/ai/chat"
    assert anonymous_client.get(alice_chat).status_code == 404
    assert anonymous_client.delete(f"{alice_chat}/history").status_code == 404

    assert _log_in(anonymous_client, "alice").status_code == 200
    assert anonymous_client.get(alice_chat).json() == {
        "messages": [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi Alice."},
        ]
    }
