import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.services.claude import ClaudeService

# Prevent Settings from reading a real .env during tests
os.environ.setdefault("WEBHOOK_AUTH_TOKEN", "test-token-123")


@pytest.fixture
def settings() -> Settings:
    """Test settings with a known token."""
    return Settings(
        webhook_auth_token="test-token-123",
        claude_work_dir="/tmp",
        claude_max_concurrent=2,
        accepted_events="task.created",
        log_level="DEBUG",
    )


@pytest.fixture
def claude_service(settings: Settings) -> ClaudeService:
    return ClaudeService(settings)


@pytest.fixture
def client(settings: Settings, claude_service: ClaudeService) -> TestClient:
    """TestClient with overridden settings and ClaudeService."""
    from main import create_app
    from app.routes import webhook

    app = create_app(settings=settings)

    # Set the claude service for the webhook route
    webhook.set_claude_service(claude_service)

    return TestClient(app)


@pytest.fixture
def valid_payload() -> dict:
    """A valid webhook payload matching the task management format."""
    return {
        "event": "task.created",
        "timestamp": "2026-02-11T11:10:52.249Z",
        "task": {
            "id": "8591d7bb-14fa-48f4-9cdb-5c1d19554514",
            "projectId": "0b8d283a-6e08-425c-b6e9-b1cb8ed62ffb",
            "sectionId": None,
            "name": "Workflow Error_fear and greed_id-9Mkvz8r0gLPB20Oy",
            "description": "NodeApiError: The connection cannot be established",
            "status": "todo",
            "priority": "medium",
            "order": 0,
            "dueDate": "2026-02-16T11:10:52.209Z",
            "customFields": None,
            "createdAt": "2026-02-11T11:10:52.228Z",
            "updatedAt": "2026-02-11T11:10:52.228Z",
        },
        "projectName": "n8n Issue Tracker",
        "sectionName": None,
    }


@pytest.fixture
def auth_headers() -> dict:
    """Valid authorization headers."""
    return {"Authorization": "Bearer test-token-123"}
