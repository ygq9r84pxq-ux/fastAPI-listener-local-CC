import logging
from typing import Optional

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.models import WebhookBody, WebhookResponse
from app.services.auth import verify_auth
from app.services.claude import ClaudeService

logger = logging.getLogger(__name__)

router = APIRouter()

# Singleton — initialized in main.py via app.state, accessed through dependency
_claude_service: Optional[ClaudeService] = None


def set_claude_service(service: ClaudeService) -> None:
    """Set the module-level ClaudeService instance (called at startup)."""
    global _claude_service
    _claude_service = service


def _get_claude_service() -> ClaudeService:
    """Dependency that returns the ClaudeService singleton."""
    assert _claude_service is not None, "ClaudeService not initialized"
    return _claude_service


@router.post("/webhook", status_code=202, response_model=WebhookResponse)
async def receive_webhook(
    payload: WebhookBody,
    _auth: None = Depends(verify_auth),
    settings: Settings = Depends(get_settings),
    claude: ClaudeService = Depends(_get_claude_service),
) -> WebhookResponse:
    """Receive a webhook from the task management system.

    - Validates the Bearer token (via dependency).
    - Checks if the event is in the accepted list.
    - Triggers Claude Code asynchronously for accepted events.
    """
    if payload.event not in settings.accepted_events_list:
        logger.info("Ignoring event: %s", payload.event)
        return WebhookResponse(
            status="ignored",
            event=payload.event,
            message=f"Event '{payload.event}' is not in accepted events list",
        )

    accepted = await claude.trigger(payload.task, payload.projectName)

    if not accepted:
        return WebhookResponse(
            status="duplicate",
            task_id=payload.task.id,
            message="Task already being processed",
        )

    logger.info("Accepted task %s from event %s", payload.task.id, payload.event)
    return WebhookResponse(
        status="processing",
        task_id=payload.task.id,
    )
