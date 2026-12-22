from app import database
from conftest import PASSWORD, first_board
from limits import (
    CARD_DETAILS_MAX_LENGTH,
    CARD_TITLE_MAX_LENGTH,
    COLUMN_TITLE_MAX_LENGTH,
)


def test_startup_creates_database_without_users(anonymous_client) -> None:
    assert database.path.is_file()
    assert database.get_user_by_username("user") is None


def test_sign_up_creates_a_starter_board(client) -> None:
    user = database.get_user_by_username("user")
    assert user is not None
    assert [board.title for board in database.list_boards(user.id)] == ["My board"]
    assert len(first_board(user.id).columns) == 5


def test_read_board_matches_frontend_data_shape(client, board_url: str) -> None:
    response = client.get(board_url)

    assert response.status_code == 200
    board = response.json()
    assert set(board) == {"id", "title", "columns", "cards"}
    assert board_url == f"/api/boards/{board['id']}"
    assert board["title"] == "My board"
    assert len(board["columns"]) == 5
    assert board["columns"][0]["title"] == "Backlog"
    assert len(board["cards"]) == 8
    first_card_id = board["columns"][0]["cardIds"][0]
    assert board["cards"][first_card_id] == {
        "id": first_card_id,
        "title": "Align roadmap themes",
        "details": "Draft quarterly themes with impact statements and metrics.",
    }


def test_column_rename_endpoint(client, board_url: str) -> None:
    board = client.get(board_url).json()
    column_id = board["columns"][1]["id"]

    response = client.patch(
        f"{board_url}/columns/{column_id}",
        json={"title": "Research"},
    )

    assert response.status_code == 200
    assert response.json() == {"id": column_id, "title": "Research"}
    updated_board = client.get(board_url).json()
    assert updated_board["columns"][1]["title"] == "Research"


def test_card_crud_and_move_endpoints(client, board_url: str) -> None:
    board = client.get(board_url).json()
    backlog_id = board["columns"][0]["id"]
    progress_id = board["columns"][2]["id"]

    created = client.post(
        f"{board_url}/columns/{backlog_id}/cards",
        json={"title": "New card", "details": "Initial details"},
    )
    assert created.status_code == 201
    card = created.json()

    second = client.post(
        f"{board_url}/columns/{backlog_id}/cards",
        json={"title": "Second card"},
    )
    assert second.status_code == 201
    second_card_id = second.json()["id"]

    updated = client.patch(
        f"{board_url}/cards/{card['id']}",
        json={"title": "Edited card", "details": "Updated details"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "id": card["id"],
        "title": "Edited card",
        "details": "Updated details",
    }

    same_column_move = client.patch(
        f"{board_url}/cards/{second_card_id}/move",
        json={"columnId": backlog_id, "position": 0},
    )
    assert same_column_move.status_code == 200
    same_column_board = client.get(board_url).json()
    assert same_column_board["columns"][0]["cardIds"][0] == second_card_id

    cross_column_move = client.patch(
        f"{board_url}/cards/{card['id']}/move",
        json={"columnId": progress_id, "position": 0},
    )
    assert cross_column_move.status_code == 200
    moved_board = client.get(board_url).json()
    assert card["id"] not in moved_board["columns"][0]["cardIds"]
    assert moved_board["columns"][2]["cardIds"][0] == card["id"]

    deleted = client.delete(f"{board_url}/cards/{second_card_id}")
    assert deleted.status_code == 204
    final_board = client.get(board_url).json()
    assert second_card_id not in final_board["cards"]
    assert second_card_id not in final_board["columns"][0]["cardIds"]


def test_card_create_endpoint_handles_empty_column(client, board_url: str) -> None:
    board = client.get(board_url).json()
    target_column = board["columns"][4]
    for card_id in target_column["cardIds"]:
        assert client.delete(
            f"{board_url}/cards/{card_id}"
        ).status_code == 204

    created = client.post(
        f"{board_url}/columns/{target_column['id']}/cards",
        json={"title": "Created in an empty column"},
    )

    assert created.status_code == 201
    updated_board = client.get(board_url).json()
    assert updated_board["columns"][4]["cardIds"] == [created.json()["id"]]


def test_api_rejects_invalid_board_resources(client, board_url: str) -> None:
    board = client.get(board_url).json()
    column_id = board["columns"][0]["id"]

    assert client.post(
        f"{board_url}/columns/missing/cards",
        json={"title": "Invalid"},
    ).status_code == 404
    assert client.patch(
        f"{board_url}/cards/missing",
        json={"title": "Invalid", "details": ""},
    ).status_code == 404
    assert client.patch(
        f"{board_url}/cards/missing/move",
        json={"columnId": column_id},
    ).status_code == 404
    assert client.delete(f"{board_url}/cards/missing").status_code == 404


def test_api_keeps_users_boards_and_cards_isolated(client, board_url: str) -> None:
    primary_board = client.get(board_url).json()
    primary_column_id = primary_board["columns"][0]["id"]
    primary_card_id = primary_board["columns"][0]["cardIds"][0]

    assert client.post(
        "/api/auth/signup", json={"username": "another", "password": PASSWORD}
    ).status_code == 201
    another_boards = client.get("/api/boards").json()["boards"]
    assert [board["id"] for board in another_boards] != [primary_board["id"]]
    another_url = f"/api/boards/{another_boards[0]['id']}"
    another_column_id = client.get(another_url).json()["columns"][0]["id"]
    card = {"title": "X", "details": ""}

    for method, url, body in (
        ("GET", board_url, None),
        ("PATCH", board_url, {"title": "Taken"}),
        ("DELETE", board_url, None),
        ("PATCH", f"{board_url}/columns/{primary_column_id}", {"title": "Taken"}),
        ("POST", f"{board_url}/columns/{primary_column_id}/cards", card),
        ("PATCH", f"{board_url}/cards/{primary_card_id}", card),
        (
            "PATCH",
            f"{board_url}/cards/{primary_card_id}/move",
            {"columnId": primary_column_id},
        ),
        ("DELETE", f"{board_url}/cards/{primary_card_id}", None),
        ("PATCH", f"{another_url}/columns/{primary_column_id}", {"title": "Taken"}),
        ("POST", f"{another_url}/columns/{primary_column_id}/cards", card),
        ("PATCH", f"{another_url}/cards/{primary_card_id}", card),
        (
            "PATCH",
            f"{another_url}/cards/{primary_card_id}/move",
            {"columnId": another_column_id},
        ),
        ("DELETE", f"{another_url}/cards/{primary_card_id}", None),
    ):
        response = client.request(method, url, json=body)
        assert response.status_code == 404, (method, url)

    assert client.post(
        "/api/auth/login", json={"username": "user", "password": PASSWORD}
    ).status_code == 200
    assert client.get(board_url).json() == primary_board


def test_board_text_limits_apply_after_trimming(client, board_url: str) -> None:
    board = client.get(board_url).json()
    column_id = board["columns"][0]["id"]
    cards_url = f"{board_url}/columns/{column_id}/cards"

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
    card_url = f"{board_url}/cards/{card['id']}"

    for body in (
        {"title": "   "},
        {"title": "t" * (CARD_TITLE_MAX_LENGTH + 1)},
        {"title": "Valid", "details": "d" * (CARD_DETAILS_MAX_LENGTH + 1)},
    ):
        assert client.post(cards_url, json=body).status_code == 422
        assert (
            client.patch(card_url, json={"details": "", **body}).status_code == 422
        )

    column_url = f"{board_url}/columns/{column_id}"
    for title in ("", "   ", "c" * (COLUMN_TITLE_MAX_LENGTH + 1)):
        assert client.patch(column_url, json={"title": title}).status_code == 422
    renamed = client.patch(
        column_url, json={"title": f" {'c' * COLUMN_TITLE_MAX_LENGTH} "}
    )
    assert renamed.json()["title"] == "c" * COLUMN_TITLE_MAX_LENGTH

    assert client.get(board_url).json()["cards"][card["id"]] == card
