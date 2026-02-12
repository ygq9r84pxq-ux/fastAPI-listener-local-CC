"""Tests for authentication validation."""


def test_valid_token_passes(client, valid_payload, auth_headers):
    """Request with correct Bearer token should succeed."""
    response = client.post("/webhook", json=valid_payload, headers=auth_headers)
    assert response.status_code == 202


def test_missing_token_returns_401(client, valid_payload):
    """Request with no Authorization header should be rejected."""
    response = client.post("/webhook", json=valid_payload)
    assert response.status_code in (401, 403)


def test_wrong_token_returns_401(client, valid_payload):
    """Request with wrong Bearer token should return 401."""
    headers = {"Authorization": "Bearer wrong-token"}
    response = client.post("/webhook", json=valid_payload, headers=headers)
    assert response.status_code == 401


def test_malformed_auth_header_rejected(client, valid_payload):
    """Request with non-Bearer auth scheme should be rejected."""
    headers = {"Authorization": "Basic dXNlcjpwYXNz"}
    response = client.post("/webhook", json=valid_payload, headers=headers)
    assert response.status_code in (401, 403)
