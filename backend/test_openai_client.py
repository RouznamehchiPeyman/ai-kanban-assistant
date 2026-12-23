from unittest.mock import Mock

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import APIError, APITimeoutError, omit

import openai_client
from conftest import mock_openai


def test_openai_check_uses_mocked_response_and_default_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mocked_client = mock_openai(monkeypatch, " 4\n")

    response = client.get("/api/ai/check")

    assert response.status_code == 200
    assert response.json() == {"answer": "4"}
    assert openai_client.AsyncOpenAI.call_args.kwargs == {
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
    monkeypatch.setenv("OPENAI_MODEL", "configured-model")
    mocked_client = mock_openai(monkeypatch, "4")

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
    assert response.json() == {
        "detail": "The AI assistant is not set up. Add OPENAI_API_KEY to .env "
        "and restart the app."
    }
    client_factory.assert_not_called()


def test_openai_check_reports_timeout(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    timeout = APITimeoutError(
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses")
    )
    mocked_client = mock_openai(monkeypatch, timeout)

    response = client.get("/api/ai/check")

    assert response.status_code == 504
    assert response.json() == {
        "detail": "The AI assistant took too long to respond. Please try again."
    }
    mocked_client.close.assert_awaited_once()


def test_openai_check_reports_api_errors(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    api_error = APIError(
        "mocked provider failure",
        request=httpx2.Request("POST", "https://api.openai.com/v1/responses"),
        body=None,
    )
    mocked_client = mock_openai(monkeypatch, api_error)

    response = client.get("/api/ai/check")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "The AI service could not complete the request. "
        "Please try again later."
    }
    mocked_client.close.assert_awaited_once()
