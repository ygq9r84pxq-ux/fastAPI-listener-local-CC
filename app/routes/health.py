import time
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.services.claude import ClaudeService

router = APIRouter()

_start_time = time.monotonic()
_start_dt = datetime.utcnow().isoformat()


class HealthResponse(BaseModel):
    status: str = "ok"
    uptime_seconds: float
    started_at: str
    active_claude_processes: int


def _get_claude_service() -> ClaudeService:
    """Dependency — same pattern as webhook route."""
    from app.routes.webhook import _claude_service

    assert _claude_service is not None, "ClaudeService not initialized"
    return _claude_service


@router.get("/health", response_model=HealthResponse)
async def health_check(
    claude: ClaudeService = Depends(_get_claude_service),
) -> HealthResponse:
    """Return service health: uptime, active Claude processes."""
    return HealthResponse(
        uptime_seconds=round(time.monotonic() - _start_time, 2),
        started_at=_start_dt,
        active_claude_processes=claude.active_count,
    )
