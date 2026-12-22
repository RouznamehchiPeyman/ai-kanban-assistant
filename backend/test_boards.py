import pytest
from fastapi.testclient import TestClient

from database import DEFAULT_COLUMN_TITLES
from limits import BOARD_TITLE_MAX_LENGTH


def _boards(client: TestClient) -> list[dict[str, str]]:
    return client.get("/api/boards").json()["boards"]


def test_create_list_and_read_boards(client: TestClient) -> None:
    starter = _boards(client)[0]

    response = client.post("/api/boards", json={"title": "  Launch plan  "})

    assert response.status_code == 201
    created = response.json()
    assert created["title"] == "Launch plan"
    assert _boards(client) == [starter, created]
    board = client.get(f"/api/boards/{created['id']}").json()
    assert board["id"] == created["id"]
    assert board["title"] == "Launch plan"
    assert [column["title"] for column in board["columns"]] == list(
        DEFAULT_COLUMN_TITLES
    )
    assert board["cards"] == {}


def test_cards_stay_on_their_own_board(client: TestClient) -> None:
    starter_id = _boards(client)[0]["id"]
    starter = client.get(f"/api/boards/{starter_id}").json()
    second_id = client.post("/api/boards", json={"title": "Second"}).json()["id"]
    second_url = f"/api/boards/{second_id}"
    second = client.get(second_url).json()

    created = client.post(
        f"{second_url}/columns/{second['columns'][0]['id']}/cards",
        json={"title": "Second board card"},
    )

    assert created.status_code == 201
    assert client.get(f"/api/boards/{starter_id}").json() == starter
    assert list(client.get(second_url).json()["cards"]) == [created.json()["id"]]
    starter_card_id = starter["columns"][0]["cardIds"][0]
    assert client.patch(
        f"{second_url}/cards/{starter_card_id}/move",
        json={"columnId": second["columns"][0]["id"]},
    ).status_code == 404
    assert client.post(
        f"{second_url}/columns/{starter['columns'][0]['id']}/cards",
        json={"title": "Wrong board"},
    ).status_code == 404


def test_rename_board(client: TestClient) -> None:
    board_id = _boards(client)[0]["id"]

    response = client.patch(f"/api/boards/{board_id}", json={"title": " Roadmap "})

    assert response.status_code == 200
    assert response.json() == {"id": board_id, "title": "Roadmap"}
    assert _boards(client) == [{"id": board_id, "title": "Roadmap"}]
    assert client.patch(
        "/api/boards/missing", json={"title": "Roadmap"}
    ).status_code == 404


@pytest.mark.parametrize("title", ["", "   ", "b" * (BOARD_TITLE_MAX_LENGTH + 1)])
def test_board_titles_are_validated(client: TestClient, title: str) -> None:
    board_id = _boards(client)[0]["id"]

    assert client.post("/api/boards", json={"title": title}).status_code == 422
    assert client.patch(
        f"/api/boards/{board_id}", json={"title": title}
    ).status_code == 422
    assert _boards(client) == [{"id": board_id, "title": "My board"}]


def test_delete_board_removes_its_cards_but_keeps_the_last_board(
    client: TestClient,
) -> None:
    starter_id = _boards(client)[0]["id"]
    second_id = client.post("/api/boards", json={"title": "Second"}).json()["id"]

    response = client.delete(f"/api/boards/{starter_id}")

    assert response.status_code == 204
    assert _boards(client) == [{"id": second_id, "title": "Second"}]
    assert client.get(f"/api/boards/{starter_id}").status_code == 404
    assert client.delete(f"/api/boards/{starter_id}").status_code == 404

    last = client.delete(f"/api/boards/{second_id}")
    assert last.status_code == 409
    assert last.json() == {"detail": "You cannot delete your only board."}
    assert _boards(client) == [{"id": second_id, "title": "Second"}]


def test_users_cannot_see_or_change_each_others_boards(client: TestClient) -> None:
    second = client.post("/api/boards", json={"title": "Private"}).json()
    client.post(
        "/api/auth/signup",
        json={"username": "another", "password": "another password"},
    )

    assert [board["title"] for board in _boards(client)] == ["My board"]
    assert client.get(f"/api/boards/{second['id']}").status_code == 404
    assert client.patch(
        f"/api/boards/{second['id']}", json={"title": "Taken"}
    ).status_code == 404
    assert client.delete(f"/api/boards/{second['id']}").status_code == 404
