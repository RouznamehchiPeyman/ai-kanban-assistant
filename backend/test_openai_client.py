from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import APIError, APITimeoutError, omit

import openai_client
from app import app, database


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setattr(database, "path", tmp_path / "kanban.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def _mock_openai_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    output_text: str = "4",
    error: Exception | None = None,
) -> tuple[Mock, Mock]:
    mocked_client = Mock()
    mocked_client.responses.create = AsyncMock(
        return_value=SimpleNamespace(output_text=output_text),
        side_effect=error,
    )
    mocked_client.close = AsyncMock()
    client_factory = Mock(return_value=mocked_client)
    monkeypatch.setattr(openai_client, "AsyncOpenAI", client_factory)
    return mocked_client, client_factory


def test_openai_check_uses_mocked_response_and_default_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    mocked_client, client_factory = _mock_openai_client(
        monkeypatch, output_text=" 4\n"
    )

    response = client.get("/api/ai/check")

    assert response.status_code == 200
    assert response.json() == {"answer": "4"}
    assert client_factory.call_args.kwargs == {
        "api_key": "unit-test-only",
        "timeout": openai_client.REQUEST_TIMEOUT_SECONDS,
        "max_retries": 0,
    }
    mocked_client.responses.create.assert_awaited_once_with(
        model=openai_client.DEFAULT_MODEL,
        input=openai_client.CHECK_QUESTION,
        instructions=omit,
        text=omit,
    )
    mocked_client.close.assert_awaited_once()


def test_openai_check_uses_configured_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.setenv("OPENAI_MODEL", "configured-model")
    mocked_client, _ = _mock_openai_client(monkeypatch)

    response = client.get("/api/ai/check")

    assert response.status_code == 200
    mocked_client.responses.create.assert_awaited_once_with(
        model="configured-model",
        input=openai_client.CHECK_QUESTION,
        instructions=omit,
        text=omit,
    )


def test_openai_check_reports_missing_key_without_creating_client(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client_factory = Mock()
    monkeypatch.setattr(openai_client, "AsyncOpenAI", client_factory)

    response = client.get("/api/ai/check")

    assert response.status_code == 503
    assert response.json() == {"detail": "OPENAI_API_KEY is not set."}
    client_factory.assert_not_called()


def test_openai_check_reports_timeout(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    timeout = APITimeoutError(
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses")
    )
    mocked_client, _ = _mock_openai_client(monkeypatch, error=timeout)

    response = client.get("/api/ai/check")

    assert response.status_code == 504
    assert response.json() == {"detail": "The OpenAI request timed out."}
    mocked_client.close.assert_awaited_once()


def test_openai_check_reports_api_errors(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    api_error = APIError(
        "mocked provider failure",
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses"),
        body=None,
    )
    mocked_client, _ = _mock_openai_client(monkeypatch, error=api_error)

    response = client.get("/api/ai/check")

    assert response.status_code == 502
    assert response.json() == {"detail": "The OpenAI API request failed."}
    mocked_client.close.assert_awaited_once()
