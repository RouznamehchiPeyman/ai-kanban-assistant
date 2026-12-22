import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

import openai_client
from app import database
from conftest import first_board
from database import AIChatMessage, DEFAULT_COLUMN_TITLES
from limits import (
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    CHAT_MESSAGE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
)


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
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    for index in range(12):
        role = "user" if index % 2 == 0 else "assistant"
        database.save_ai_chat_message(
            first_board(user.id).id, role, f"history-{index}"
        )
    mocked_client, _ = _mock_openai(
        monkeypatch, _structured_response("The board has five columns.")
    )
    expected_board = client.get(board_url).json()

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "Summarize my board."},
    )

    assert response.status_code == 200
    request_arguments = mocked_client.responses.create.call_args.kwargs
    request_payload = json.loads(request_arguments["input"])
    assert request_payload == {
        "board": expected_board,
        "column_reference": [
            {"column_id": column["id"], "column_title": column["title"]}
            for column in expected_board["columns"]
        ],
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
    assert "Never use a column title, column array index" in request_arguments[
        "instructions"
    ]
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
    expected_column_ids = [column["id"] for column in expected_board["columns"]]
    target_column_variants = [
        variant
        for variant in operation_variants
        if variant["properties"]["column_id"]["type"] == "string"
    ]
    assert len(target_column_variants) == 3
    for variant in target_column_variants:
        assert variant["properties"]["column_id"]["enum"] == expected_column_ids
        assert all(
            column["id"] in variant["properties"]["column_id"]["description"]
            and column["title"]
            in variant["properties"]["column_id"]["description"]
            for column in expected_board["columns"]
        )
    move_schema = next(
        variant
        for variant in operation_variants
        if variant["properties"]["type"]["enum"] == ["move_card"]
    )
    assert "not a column index" in move_schema["properties"]["position"][
        "description"
    ]


def test_text_only_chat_saves_history_without_changing_the_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = first_board(user.id)
    assert before is not None
    _mock_openai(monkeypatch, _structured_response("The board is about delivery work."))

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "What is my board about?"},
    )

    after = first_board(user.id)
    assert response.status_code == 200
    assert response.json()["message"] == "The board is about delivery work."
    assert after == before
    assert database.get_recent_ai_messages(first_board(user.id).id) == [
        AIChatMessage(role="user", content="What is my board about?"),
        AIChatMessage(
            role="assistant", content="The board is about delivery work."
        ),
    ]


def test_ai_can_create_and_edit_cards_with_empty_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = first_board(user.id)
    assert before is not None
    first_column = before.columns[0]
    existing_card = first_column.cards[0]
    _mock_openai(
        monkeypatch,
        _structured_response(
            "Done.",
            [
                _operation(
                    "create_card",
                    column_id=first_column.id,
                    title="Fix login",
                    details="",
                ),
                _operation(
                    "edit_card",
                    card_id=existing_card.id,
                    title="Renamed only",
                    details="",
                ),
            ],
        ),
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "Add Fix login and rename the first card."},
    )

    assert response.status_code == 200
    after = first_board(user.id)
    assert after is not None
    cards = {card.title: card.details for card in after.columns[0].cards}
    assert cards["Fix login"] == ""
    assert cards["Renamed only"] == ""


def test_long_ai_reply_is_accepted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    long_reply = "x" * 2000
    _mock_openai(monkeypatch, _structured_response(long_reply))

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "Explain my board in detail."},
    )

    assert response.status_code == 200
    assert response.json()["message"] == long_reply


def test_chat_applies_all_supported_operations_atomically(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board = first_board(user.id)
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
        f"{board_url}/ai/chat",
        json={"message": "Update several items on my board."},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "I updated several cards."
    result = first_board(user.id)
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
        message.content for message in database.get_recent_ai_messages(first_board(user.id).id)
    ] == ["Update several items on my board.", "I updated several cards."]


@pytest.mark.parametrize(
    "target_index",
    range(len(DEFAULT_COLUMN_TITLES)),
    ids=DEFAULT_COLUMN_TITLES,
)
def test_ai_create_targets_each_column_by_id(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    target_index: int, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board = first_board(user.id)
    assert board is not None
    target_column = board.columns[target_index]
    title = f"AI create target {target_index}"
    _mock_openai(
        monkeypatch,
        _structured_response(
            "I created the card.",
            [
                _operation(
                    "create_card",
                    column_id=target_column.id,
                    title=title,
                    details="Created by a column placement test.",
                )
            ],
        ),
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": f"Create {title} in {target_column.title}."},
    )

    assert response.status_code == 200
    result = first_board(user.id)
    assert result is not None
    locations = [
        column.id
        for column in result.columns
        for card in column.cards
        if card.title == title
    ]
    assert locations == [target_column.id]


@pytest.mark.parametrize(
    "target_index",
    range(len(DEFAULT_COLUMN_TITLES)),
    ids=DEFAULT_COLUMN_TITLES,
)
def test_ai_move_targets_each_column_by_id(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    target_index: int, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board = first_board(user.id)
    assert board is not None
    target_column = board.columns[target_index]
    source_column = board.columns[(target_index + 1) % len(board.columns)]
    card = source_column.cards[0]
    _mock_openai(
        monkeypatch,
        _structured_response(
            "I moved the card.",
            [
                _operation(
                    "move_card",
                    card_id=card.id,
                    column_id=target_column.id,
                    position=0,
                )
            ],
        ),
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={
            "message": f"Move {card.title} from {source_column.title} to "
            f"{target_column.title}."
        },
    )

    assert response.status_code == 200
    result = first_board(user.id)
    assert result is not None
    locations = [
        column.id
        for column in result.columns
        for result_card in column.cards
        if result_card.id == card.id
    ]
    assert locations == [target_column.id]


def test_ai_move_into_empty_column_starts_at_zero(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board = first_board(user.id)
    assert board is not None
    source_column = board.columns[2]
    target_column = board.columns[4]
    moving_card = source_column.cards[0]
    for card in target_column.cards:
        assert database.delete_card(card.id)
    _mock_openai(
        monkeypatch,
        _structured_response(
            "I moved the card into the empty column.",
            [
                _operation(
                    "move_card",
                    card_id=moving_card.id,
                    column_id=target_column.id,
                    position=0,
                )
            ],
        ),
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": f"Move {moving_card.title} to Done."},
    )

    assert response.status_code == 200
    result = first_board(user.id)
    assert result is not None
    assert [(card.id, card.position) for card in result.columns[4].cards] == [
        (moving_card.id, 0)
    ]


def test_invalid_structured_output_is_rejected_without_changes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = first_board(user.id)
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
        f"{board_url}/ai/chat",
        json={"message": "Add a column."},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI returned a response the app could not use. "
        "No changes were applied. Please try again."
    )
    assert first_board(user.id) == before
    assert database.get_recent_ai_messages(first_board(user.id).id) == []


@pytest.mark.parametrize("invalid_id", ["card", "column"])
def test_unknown_ids_reject_the_whole_update(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    invalid_id: str, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = first_board(user.id)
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
        f"{board_url}/ai/chat",
        json={"message": "Change my board."},
    )

    assert response.status_code == 502
    assert "no changes were applied" in response.json()["detail"].lower()
    assert first_board(user.id) == before
    assert database.get_recent_ai_messages(first_board(user.id).id) == []


def test_rejects_card_ids_from_another_users_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    another_user = database.create_user("another", "unused-hash")
    assert user is not None
    assert another_user is not None
    another_board = first_board(another_user.id)
    assert another_board is not None
    another_card = database.create_card(another_board.columns[0].id, "Private card")
    before = first_board(user.id)
    assert before is not None
    _mock_openai(
        monkeypatch,
        _structured_response(
            "I removed that card.",
            [_operation("delete_card", card_id=another_card.id)],
        ),
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "Delete the other user's card."},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI referred to a card or column that is not on this board. "
        "No changes were applied."
    )
    assert first_board(user.id) == before
    assert database.get_card(another_card.id) == another_card


def test_chat_request_rejects_client_supplied_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    mocked_client, _ = _mock_openai(
        monkeypatch, _structured_response("No request should be sent.")
    )

    response = client.post(
        f"{board_url}/ai/chat",
        json={"message": "Hello", "board": {"columns": [], "cards": {}}},
    )

    assert response.status_code == 422
    mocked_client.responses.create.assert_not_awaited()


def test_chat_history_endpoint_returns_saved_messages_without_openai(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    board_id = first_board(user.id).id
    database.save_ai_chat_message(board_id, "user", "What is in my backlog?")
    database.save_ai_chat_message(board_id, "assistant", "There are two cards.")
    mocked_client = Mock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", mocked_client)

    response = client.get(f"{board_url}/ai/chat")

    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            {"role": "user", "content": "What is in my backlog?"},
            {"role": "assistant", "content": "There are two cards."},
        ]
    }
    mocked_client.assert_not_called()


def test_clear_chat_history_only_deletes_the_selected_boards_messages(
    client: TestClient, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    another_user = database.create_user("another", "unused-hash")
    assert user is not None
    assert another_user is not None
    user_board_before = first_board(user.id)
    second_board = database.create_board(user.id, "Second")
    another_board_before = first_board(another_user.id)
    database.save_ai_chat_message(user_board_before.id, "user", "Clear this.")
    database.save_ai_chat_message(user_board_before.id, "assistant", "Okay.")
    database.save_ai_chat_message(second_board.id, "user", "Keep my board chat.")
    database.save_ai_chat_message(another_board_before.id, "user", "Keep mine.")

    response = client.delete(f"{board_url}/ai/chat/history")

    assert response.status_code == 204
    assert database.get_ai_chat_history(user_board_before.id) == []
    assert database.get_ai_chat_history(second_board.id) == [
        AIChatMessage(role="user", content="Keep my board chat.")
    ]
    assert database.get_ai_chat_history(another_board_before.id) == [
        AIChatMessage(role="user", content="Keep mine.")
    ]
    assert first_board(user.id) == user_board_before
    assert first_board(another_user.id) == another_board_before


@pytest.mark.parametrize("message", ["   ", "m" * (CHAT_MESSAGE_MAX_LENGTH + 1)])
def test_chat_rejects_blank_and_too_long_messages(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, message: str, board_url: str
) -> None:
    mocked_client, _ = _mock_openai(monkeypatch)

    response = client.post(f"{board_url}/ai/chat", json={"message": message})

    assert response.status_code == 422
    mocked_client.responses.create.assert_not_called()


def test_chat_accepts_a_max_length_message_after_trimming(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    _mock_openai(monkeypatch, _structured_response("Got it."))
    message = "m" * CHAT_MESSAGE_MAX_LENGTH

    response = client.post(
        f"{board_url}/ai/chat", json={"message": f"  {message}  "}
    )

    assert response.status_code == 200
    user = database.get_user_by_username("user")
    assert user is not None
    assert database.get_recent_ai_messages(first_board(user.id).id)[0].content == message


@pytest.mark.parametrize(
    "field, value",
    [
        ("card_title", "t" * (CARD_TITLE_MAX_LENGTH + 1)),
        ("card_details", "d" * (CARD_DETAILS_MAX_LENGTH + 1)),
        ("column_title", "c" * (COLUMN_TITLE_MAX_LENGTH + 1)),
    ],
)
def test_ai_operations_over_text_limits_are_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, field: str, value: str,
    board_url: str,
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    before = first_board(user.id)
    assert before is not None
    column_id = before.columns[0].id
    operation = {
        "card_title": _operation(
            "create_card", column_id=column_id, title=value, details=""
        ),
        "card_details": _operation(
            "create_card", column_id=column_id, title="Valid", details=value
        ),
        "column_title": _operation(
            "rename_column", column_id=column_id, title=value
        ),
    }[field]
    _mock_openai(monkeypatch, _structured_response("Done.", [operation]))

    response = client.post(
        f"{board_url}/ai/chat", json={"message": "Change my board."}
    )

    assert response.status_code == 502
    assert first_board(user.id) == before


def test_chat_reads_and_edits_only_the_selected_board(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    starter_before = first_board(user.id)
    second_id = client.post("/api/boards", json={"title": "Second"}).json()["id"]
    second_url = f"/api/boards/{second_id}"
    second = client.get(second_url).json()
    mocked_client, _ = _mock_openai(
        monkeypatch,
        _structured_response(
            "Added it.",
            [
                _operation(
                    "create_card",
                    column_id=second["columns"][0]["id"],
                    title="Second board task",
                    details="",
                )
            ],
        ),
        _structured_response(
            "Deleted it.",
            [
                _operation(
                    "delete_card", card_id=starter_before.columns[0].cards[0].id
                )
            ],
        ),
    )

    response = client.post(f"{second_url}/ai/chat", json={"message": "Add a task."})

    assert response.status_code == 200
    payload = json.loads(mocked_client.responses.create.call_args.kwargs["input"])
    assert payload["board"] == second
    titles = [card["title"] for card in response.json()["board"]["cards"].values()]
    assert titles == ["Second board task"]
    assert first_board(user.id) == starter_before

    rejected = client.post(f"{second_url}/ai/chat", json={"message": "Delete it."})

    assert rejected.status_code == 502
    assert first_board(user.id) == starter_before


def test_chat_on_another_users_board_never_calls_openai(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    mocked_client, _ = _mock_openai(monkeypatch)
    client.post(
        "/api/auth/signup",
        json={"username": "another", "password": "another password"},
    )

    response = client.post(f"{board_url}/ai/chat", json={"message": "Hello"})

    assert response.status_code == 404
    mocked_client.responses.create.assert_not_called()


def test_each_board_keeps_its_own_chat_history_and_ai_context(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, board_url: str
) -> None:
    second_id = client.post("/api/boards", json={"title": "Second"}).json()["id"]
    second_url = f"/api/boards/{second_id}"
    mocked_client, _ = _mock_openai(
        monkeypatch,
        _structured_response("First board reply."),
        _structured_response("Second board reply."),
        _structured_response("First board again."),
    )

    assert client.post(
        f"{board_url}/ai/chat", json={"message": "About the first board"}
    ).status_code == 200
    assert client.post(
        f"{second_url}/ai/chat", json={"message": "About the second board"}
    ).status_code == 200
    assert client.post(
        f"{board_url}/ai/chat", json={"message": "First board follow-up"}
    ).status_code == 200

    payloads = [
        json.loads(call.kwargs["input"])
        for call in mocked_client.responses.create.call_args_list
    ]
    assert payloads[1]["board"]["title"] == "Second"
    assert payloads[1]["conversation_history"] == []
    assert payloads[2]["conversation_history"] == [
        {"role": "user", "content": "About the first board"},
        {"role": "assistant", "content": "First board reply."},
    ]
    assert client.get(f"{second_url}/ai/chat").json() == {
        "messages": [
            {"role": "user", "content": "About the second board"},
            {"role": "assistant", "content": "Second board reply."},
        ]
    }
    assert [
        message["content"]
        for message in client.get(f"{board_url}/ai/chat").json()["messages"]
    ] == [
        "About the first board",
        "First board reply.",
        "First board follow-up",
        "First board again.",
    ]

    assert client.delete(second_url).status_code == 204
    assert client.get(f"{second_url}/ai/chat").status_code == 404
    assert len(client.get(f"{board_url}/ai/chat").json()["messages"]) == 4
