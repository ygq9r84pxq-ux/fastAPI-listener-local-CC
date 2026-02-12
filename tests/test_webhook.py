"""Tests for the webhook endpoint."""

from unittest.mock import AsyncMock, patch


def test_accepted_event_returns_202(client, valid_payload, auth_headers):
    """task.created event should return 202 and trigger processing."""
    with patch("app.routes.webhook._claude_service") as mock_service:
        mock_service.trigger = AsyncMock(return_value=True)

        response = client.post("/webhook", json=valid_payload, headers=auth_headers)

        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "processing"
        assert data["task_id"] == valid_payload["task"]["id"]


def test_ignored_event_returns_202_with_ignored_status(client, valid_payload, auth_headers):
    """Events not in the accepted list should be ignored."""
    valid_payload["event"] = "task.updated"

    response = client.post("/webhook", json=valid_payload, headers=auth_headers)

    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "ignored"
    assert data["event"] == "task.updated"


def test_duplicate_task_returns_duplicate_status(client, valid_payload, auth_headers):
    """Second webhook for the same task ID should return duplicate."""
    with patch("app.routes.webhook._claude_service") as mock_service:
        mock_service.trigger = AsyncMock(return_value=False)

        response = client.post("/webhook", json=valid_payload, headers=auth_headers)

        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "duplicate"


def test_invalid_body_returns_422(client, auth_headers):
    """Missing required fields should return 422."""
    response = client.post("/webhook", json={"bad": "data"}, headers=auth_headers)
    assert response.status_code == 422


def test_missing_task_description_accepted(client, valid_payload, auth_headers):
    """Task with no description should still be accepted."""
    valid_payload["task"]["description"] = None

    with patch("app.routes.webhook._claude_service") as mock_service:
        mock_service.trigger = AsyncMock(return_value=True)

        response = client.post("/webhook", json=valid_payload, headers=auth_headers)

        assert response.status_code == 202
        assert response.json()["status"] == "processing"
