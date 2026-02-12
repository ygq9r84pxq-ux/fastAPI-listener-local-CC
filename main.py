import logging
import signal
import sys

import uvicorn
from fastapi import FastAPI

from app.config import get_settings
from app.middleware import RequestLoggingMiddleware
from app.routes import health, webhook
from app.services.claude import ClaudeService


def _configure_logging(level: str) -> None:
    """Set up structured logging to stdout."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def create_app(settings: "Settings | None" = None) -> FastAPI:
    """Application factory — assembles the FastAPI app.

    Args:
        settings: Optional settings override (used in tests).
    """
    from app.config import Settings  # noqa: F811 — for type hint

    if settings is None:
        settings = get_settings()
    _configure_logging(settings.log_level)

    app = FastAPI(
        title="Webhook Listener",
        description="Receives task management webhooks and triggers Claude Code",
        version="1.0.0",
    )

    # Middleware
    app.add_middleware(RequestLoggingMiddleware)

    # Services
    claude_service = ClaudeService(settings)
    webhook.set_claude_service(claude_service)

    # Override settings dependency for this app instance
    app.dependency_overrides[get_settings] = lambda: settings

    # Routes
    app.include_router(webhook.router)
    app.include_router(health.router)

    # Graceful shutdown — wait for active Claude processes
    _register_shutdown(claude_service)

    return app


def _register_shutdown(claude_service: ClaudeService) -> None:
    """On SIGTERM/SIGINT, log active processes before exiting."""
    original_sigterm = signal.getsignal(signal.SIGTERM)
    original_sigint = signal.getsignal(signal.SIGINT)

    def _handle_shutdown(signum: int, frame: object) -> None:
        logger = logging.getLogger(__name__)
        active = claude_service.active_count
        if active > 0:
            logger.warning(
                "Shutting down with %d active Claude process(es). "
                "They will be terminated.",
                active,
            )
        else:
            logger.info("Shutting down gracefully — no active Claude processes.")

        # Re-raise original handler
        if signum == signal.SIGTERM and callable(original_sigterm):
            original_sigterm(signum, frame)
        elif signum == signal.SIGINT and callable(original_sigint):
            original_sigint(signum, frame)
        sys.exit(0)

    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)


app = create_app()


if __name__ == "__main__":
    settings = get_settings()

    uvicorn_kwargs: dict = {
        "host": settings.host,
        "port": settings.port,
        "log_level": settings.log_level.lower(),
    }

    if settings.use_ssl and settings.ssl_certfile and settings.ssl_keyfile:
        uvicorn_kwargs["ssl_certfile"] = settings.ssl_certfile
        uvicorn_kwargs["ssl_keyfile"] = settings.ssl_keyfile

    uvicorn.run("main:app", **uvicorn_kwargs)
