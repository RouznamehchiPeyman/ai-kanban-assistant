from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_hello_api() -> None:
    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.json() == {"message": "Hello from FastAPI"}


def test_index_served() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Kanban Studio" in response.text
