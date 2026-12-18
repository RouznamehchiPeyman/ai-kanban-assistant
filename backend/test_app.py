from fastapi.testclient import TestClient

from app import app, database

client = TestClient(app)


def test_hello_api() -> None:
    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.json() == {"message": "Hello from FastAPI"}


def test_index_served() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Kanban Studio" in response.text


def test_startup_creates_database(monkeypatch, tmp_path) -> None:
    database_path = tmp_path / "nested" / "kanban.sqlite3"
    monkeypatch.setattr(database, "path", database_path)

    with TestClient(app) as startup_client:
        response = startup_client.get("/api/hello")

    assert response.status_code == 200
    assert database_path.is_file()
