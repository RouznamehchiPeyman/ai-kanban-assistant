import pytest
from fastapi.testclient import TestClient

from app import app, database
from limits import (
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "path", tmp_path / "kanban.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def test_hello_api(client) -> None:
    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.json() == {"message": "Hello from FastAPI"}


def test_index_served(client) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Kanban Studio" in response.text


def test_startup_creates_and_seeds_database(client) -> None:
    assert database.path.is_file()
    user = database.get_user_by_username("user")
    assert user is not None
    board = database.get_board_for_user(user.id)
    assert board is not None
    assert len(board.columns) == 5


def test_read_board_matches_frontend_data_shape(client) -> None:
    response = client.get("/api/users/user/board")

    assert response.status_code == 200
    board = response.json()
    assert set(board) == {"columns", "cards"}
    assert len(board["columns"]) == 5
    assert board["columns"][0]["title"] == "Backlog"
    assert len(board["cards"]) == 8
    first_card_id = board["columns"][0]["cardIds"][0]
    assert board["cards"][first_card_id] == {
        "id": first_card_id,
        "title": "Align roadmap themes",
        "details": "Draft quarterly themes with impact statements and metrics.",
    }


def test_column_rename_endpoint(client) -> None:
    board = client.get("/api/users/user/board").json()
    column_id = board["columns"][1]["id"]

    response = client.patch(
        f"/api/users/user/board/columns/{column_id}",
        json={"title": "Research"},
    )

    assert response.status_code == 200
    assert response.json() == {"id": column_id, "title": "Research"}
    updated_board = client.get("/api/users/user/board").json()
    assert updated_board["columns"][1]["title"] == "Research"


def test_card_crud_and_move_endpoints(client) -> None:
    board = client.get("/api/users/user/board").json()
    backlog_id = board["columns"][0]["id"]
    progress_id = board["columns"][2]["id"]

    created = client.post(
        f"/api/users/user/board/columns/{backlog_id}/cards",
        json={"title": "New card", "details": "Initial details"},
    )
    assert created.status_code == 201
    card = created.json()

    second = client.post(
        f"/api/users/user/board/columns/{backlog_id}/cards",
        json={"title": "Second card"},
    )
    assert second.status_code == 201
    second_card_id = second.json()["id"]

    updated = client.patch(
        f"/api/users/user/board/cards/{card['id']}",
        json={"title": "Edited card", "details": "Updated details"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "id": card["id"],
        "title": "Edited card",
        "details": "Updated details",
    }

    same_column_move = client.patch(
        f"/api/users/user/board/cards/{second_card_id}/move",
        json={"columnId": backlog_id, "position": 0},
    )
    assert same_column_move.status_code == 200
    same_column_board = client.get("/api/users/user/board").json()
    assert same_column_board["columns"][0]["cardIds"][0] == second_card_id

    cross_column_move = client.patch(
        f"/api/users/user/board/cards/{card['id']}/move",
        json={"columnId": progress_id, "position": 0},
    )
    assert cross_column_move.status_code == 200
    moved_board = client.get("/api/users/user/board").json()
    assert card["id"] not in moved_board["columns"][0]["cardIds"]
    assert moved_board["columns"][2]["cardIds"][0] == card["id"]

    deleted = client.delete(f"/api/users/user/board/cards/{second_card_id}")
    assert deleted.status_code == 204
    final_board = client.get("/api/users/user/board").json()
    assert second_card_id not in final_board["cards"]
    assert second_card_id not in final_board["columns"][0]["cardIds"]


def test_card_create_endpoint_handles_empty_column(client) -> None:
    board = client.get("/api/users/user/board").json()
    target_column = board["columns"][4]
    for card_id in target_column["cardIds"]:
        assert client.delete(
            f"/api/users/user/board/cards/{card_id}"
        ).status_code == 204

    created = client.post(
        f"/api/users/user/board/columns/{target_column['id']}/cards",
        json={"title": "Created in an empty column"},
    )

    assert created.status_code == 201
    updated_board = client.get("/api/users/user/board").json()
    assert updated_board["columns"][4]["cardIds"] == [created.json()["id"]]


def test_api_rejects_unknown_users_and_invalid_board_resources(client) -> None:
    board = client.get("/api/users/user/board").json()
    column_id = board["columns"][0]["id"]

    assert client.get("/api/users/missing/board").status_code == 404
    assert client.post(
        "/api/users/user/board/columns/missing/cards",
        json={"title": "Invalid"},
    ).status_code == 404
    assert client.patch(
        "/api/users/user/board/cards/missing",
        json={"title": "Invalid", "details": ""},
    ).status_code == 404
    assert client.patch(
        "/api/users/user/board/cards/missing/move",
        json={"columnId": column_id},
    ).status_code == 404
    assert client.delete("/api/users/user/board/cards/missing").status_code == 404


def test_api_keeps_users_boards_and_cards_isolated(client) -> None:
    primary_board = client.get("/api/users/user/board").json()
    primary_column_id = primary_board["columns"][0]["id"]
    primary_card_id = primary_board["columns"][0]["cardIds"][0]

    another_user = database.create_user("another")
    database.create_board(another_user.id)
    another_board = client.get("/api/users/another/board").json()

    assert len(another_board["columns"]) == 5
    assert another_board["cards"] == {}
    assert client.patch(
        f"/api/users/another/board/columns/{primary_column_id}",
        json={"title": "Cross-user edit"},
    ).status_code == 404
    assert client.patch(
        f"/api/users/another/board/cards/{primary_card_id}",
        json={"title": "Cross-user edit", "details": ""},
    ).status_code == 404


def test_board_text_limits_apply_after_trimming(client) -> None:
    board = client.get("/api/users/user/board").json()
    column_id = board["columns"][0]["id"]
    cards_url = f"/api/users/user/board/columns/{column_id}/cards"

    created = client.post(
        cards_url,
        json={
            "title": f"  {'t' * CARD_TITLE_MAX_LENGTH}  ",
            "details": f"  {'d' * CARD_DETAILS_MAX_LENGTH}  ",
        },
    )
    assert created.status_code == 201
    card = created.json()
    assert card["title"] == "t" * CARD_TITLE_MAX_LENGTH
    assert card["details"] == "d" * CARD_DETAILS_MAX_LENGTH
    card_url = f"/api/users/user/board/cards/{card['id']}"

    for body in (
        {"title": "   "},
        {"title": "t" * (CARD_TITLE_MAX_LENGTH + 1)},
        {"title": "Valid", "details": "d" * (CARD_DETAILS_MAX_LENGTH + 1)},
    ):
        assert client.post(cards_url, json=body).status_code == 422
        assert (
            client.patch(card_url, json={"details": "", **body}).status_code == 422
        )

    column_url = f"/api/users/user/board/columns/{column_id}"
    for title in ("", "   ", "c" * (COLUMN_TITLE_MAX_LENGTH + 1)):
        assert client.patch(column_url, json={"title": title}).status_code == 422
    renamed = client.patch(
        column_url, json={"title": f" {'c' * COLUMN_TITLE_MAX_LENGTH} "}
    )
    assert renamed.json()["title"] == "c" * COLUMN_TITLE_MAX_LENGTH

    assert client.get("/api/users/user/board").json()["cards"][card["id"]] == card
