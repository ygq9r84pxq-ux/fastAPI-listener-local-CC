"""Tests for the health endpoint."""


def test_health_returns_200(client):
    """Health endpoint should return 200 with status info."""
    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert "uptime_seconds" in data
    assert "started_at" in data
    assert "active_claude_processes" in data


def test_health_shows_zero_active_processes(client):
    """With no tasks running, active processes should be 0."""
    response = client.get("/health")
    data = response.json()
    assert data["active_claude_processes"] == 0
