import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

import openai_client
from app import app, database
from database import AIChatMessage


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setattr(database, "path", tmp_path / "kanban.sqlite3")
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def _mock_openai(
    monkeypatch: pytest.MonkeyPatch, *outputs: str
) -> tuple[Mock, Mock]:
    mocked_client = Mock()
    mocked_client.responses.create = AsyncMock(
        side_effect=[
            SimpleNamespace(output_text=output) for output in outputs
        ]
    )
    mocked_client.close = AsyncMock()
    client_factory = Mock(return_value=mocked_client)
    monkeypatch.setattr(openai_client, "AsyncOpenAI", client_factory)
    return mocked_client, client_factory


def _structured_response(
    message: str, operations: list[dict[str, object]] | None = None
) -> str:
    return json.dumps({"message": message, "board_update": operations})


def _operation(operation_type: str, **fields: object) -> dict[str, object]:
    operation: dict[str, object] = {
        "type": operation_type,
        "card_id": None,
        "column_id": None,
        "title": None,
        "details": None,
        "position": None,
    }
    operation.update(fields)
    return operation


def test_chat_sends_server_board_and_only_recent_history(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    for index in range(12):
        role = "user" if index % 2 == 0 else "assistant"
        database.save_ai_chat_message(user.id, role, f"history-{index}")
    mocked_client, _ = _mock_openai(
        monkeypatch, _structured_response("The board has five columns.")
    )
    expected_board = client.get("/api/users/user/board").json()

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Summarize my board."},
    )

    assert response.status_code == 200
    request_arguments = mocked_client.responses.create.call_args.kwargs
    request_payload = json.loads(request_arguments["input"])
    assert request_payload == {
        "board": expected_board,
        "conversation_history": [
            {
                "role": "user" if index % 2 == 0 else "assistant",
                "content": f"history-{index}",
            }
            for index in range(2, 12)
        ],
        "message": "Summarize my board.",
    }
    assert request_arguments["model"] == openai_client.DEFAULT_MODEL
    assert "Never add or remove columns." in request_arguments["instructions"]
    text_format = request_arguments["text"]["format"]
    assert text_format["type"] == "json_schema"
    assert text_format["strict"] is True
    assert text_format["schema"]["additionalProperties"] is False
    operation_variants = text_format["schema"]["properties"]["board_update"][
        "items"
    ]["anyOf"]
    assert len(operation_variants) == 5
    assert all(
        variant["additionalProperties"] is False
        and variant["required"]
        == ["type", "card_id", "column_id", "title", "details", "position"]
        for variant in operation_variants
    )


def test_text_only_chat_saves_history_without_changing_the_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = database.get_board_for_user(user.id)
    assert before is not None
    _mock_openai(monkeypatch, _structured_response("The board is about delivery work."))

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "What is my board about?"},
    )

    after = database.get_board_for_user(user.id)
    assert response.status_code == 200
    assert response.json()["message"] == "The board is about delivery work."
    assert after == before
    assert database.get_recent_ai_messages(user.id) == [
        AIChatMessage(role="user", content="What is my board about?"),
        AIChatMessage(
            role="assistant", content="The board is about delivery work."
        ),
    ]


def test_chat_applies_all_supported_operations_atomically(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board = database.get_board_for_user(user.id)
    assert board is not None
    backlog, discovery, progress, review, _ = board.columns
    edited_card, moved_card = backlog.cards
    deleted_card = discovery.cards[0]
    operations = [
        _operation(
            "create_card",
            column_id=backlog.id,
            title="AI-created card",
            details="Created by the board assistant.",
        ),
        _operation(
            "edit_card",
            card_id=edited_card.id,
            title="AI-edited card",
            details="Updated by the board assistant.",
        ),
        _operation(
            "move_card",
            card_id=moved_card.id,
            column_id=progress.id,
            position=1,
        ),
        _operation("delete_card", card_id=deleted_card.id),
        _operation("rename_column", column_id=review.id, title="AI Review"),
    ]
    _mock_openai(
        monkeypatch,
        _structured_response("I updated several cards.", operations),
    )

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Update several items on my board."},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "I updated several cards."
    result = database.get_board_for_user(user.id)
    assert result is not None
    assert len(result.columns) == 5
    assert result.columns[3].title == "AI Review"
    assert [(card.title, card.details) for card in result.columns[0].cards] == [
        ("AI-edited card", "Updated by the board assistant."),
        ("AI-created card", "Created by the board assistant."),
    ]
    assert [card.id for card in result.columns[2].cards][1] == moved_card.id
    assert database.get_card(deleted_card.id) is None
    assert all(
        [card.position for card in column.cards] == list(range(len(column.cards)))
        for column in result.columns
    )
    assert [
        message.content for message in database.get_recent_ai_messages(user.id)
    ] == ["Update several items on my board.", "I updated several cards."]


def test_invalid_structured_output_is_rejected_without_changes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = database.get_board_for_user(user.id)
    assert before is not None
    _mock_openai(
        monkeypatch,
        json.dumps(
            {
                "message": "I added a column.",
                "board_update": [_operation("add_column", title="Extra")],
            }
        ),
    )

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Add a column."},
    )

    assert response.status_code == 502
    assert "invalid response" in response.json()["detail"]
    assert database.get_board_for_user(user.id) == before
    assert database.get_recent_ai_messages(user.id) == []


@pytest.mark.parametrize("invalid_id", ["card", "column"])
def test_unknown_ids_reject_the_whole_update(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    invalid_id: str,
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = database.get_board_for_user(user.id)
    assert before is not None
    first_column = before.columns[0]
    operations = [
        _operation(
            "rename_column",
            column_id=first_column.id,
            title="Must roll back",
        )
    ]
    if invalid_id == "card":
        operations.append(_operation("delete_card", card_id="unknown-card"))
    else:
        operations.append(
            _operation(
                "create_card",
                column_id="unknown-column",
                title="Must not be created",
                details="",
            )
        )
    _mock_openai(
        monkeypatch,
        _structured_response("I made the requested changes.", operations),
    )

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Change my board."},
    )

    assert response.status_code == 502
    assert "no changes were applied" in response.json()["detail"].lower()
    assert database.get_board_for_user(user.id) == before
    assert database.get_recent_ai_messages(user.id) == []


def test_rejects_card_ids_from_another_users_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    another_user = database.create_user("another")
    assert user is not None
    another_board = database.create_board(another_user.id)
    another_card = database.create_card(another_board.columns[0].id, "Private card")
    before = database.get_board_for_user(user.id)
    assert before is not None
    _mock_openai(
        monkeypatch,
        _structured_response(
            "I removed that card.",
            [_operation("delete_card", card_id=another_card.id)],
        ),
    )

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Delete the other user's card."},
    )

    assert response.status_code == 502
    assert "outside this user's board" in response.json()["detail"]
    assert database.get_board_for_user(user.id) == before
    assert database.get_card(another_card.id) == another_card


def test_chat_request_rejects_client_supplied_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mocked_client, _ = _mock_openai(
        monkeypatch, _structured_response("No request should be sent.")
    )

    response = client.post(
        "/api/users/user/ai/chat",
        json={"message": "Hello", "board": {"columns": [], "cards": {}}},
    )

    assert response.status_code == 422
    mocked_client.responses.create.assert_not_awaited()


def test_chat_history_endpoint_returns_saved_messages_without_openai(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    database.save_ai_chat_message(user.id, "user", "What is in my backlog?")
    database.save_ai_chat_message(user.id, "assistant", "There are two cards.")
    mocked_client = Mock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", mocked_client)

    response = client.get("/api/users/user/ai/chat")

    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            {"role": "user", "content": "What is in my backlog?"},
            {"role": "assistant", "content": "There are two cards."},
        ]
    }
    mocked_client.assert_not_called()


def test_chat_history_endpoint_rejects_unknown_user(client: TestClient) -> None:
    response = client.get("/api/users/missing/ai/chat")

    assert response.status_code == 404
