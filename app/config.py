from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    # Auth
    webhook_auth_token: str

    # Claude Code
    claude_work_dir: str = "."
    claude_max_concurrent: int = 3

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    use_ssl: bool = False
    ssl_certfile: str = ""
    ssl_keyfile: str = ""

    # Events
    accepted_events: str = "task.created"

    # Logging
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def accepted_events_list(self) -> List[str]:
        """Parse comma-separated events into a list."""
        return [e.strip() for e in self.accepted_events.split(",") if e.strip()]


def get_settings() -> Settings:
    """Factory for Settings — makes it easy to override in tests."""
    return Settings()
