import pytest
from fastapi.testclient import TestClient

from app import app, database

PASSWORD = "correct horse battery"


@pytest.fixture
def anonymous_client(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setattr(database, "path", tmp_path / "kanban.sqlite3")
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient) -> TestClient:
    response = anonymous_client.post(
        "/api/auth/signup", json={"username": "user", "password": PASSWORD}
    )
    assert response.status_code == 201
    return anonymous_client
