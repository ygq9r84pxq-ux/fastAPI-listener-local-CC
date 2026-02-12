import asyncio
import logging
import os
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from app.config import Settings
from app.models import TaskData

logger = logging.getLogger(__name__)

# Track recently processed task IDs to prevent duplicates
_MAX_RECENT_TASKS = 1000


class ClaudeService:
    """Manages spawning Claude Code subprocesses to handle error tickets."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._semaphore = asyncio.Semaphore(settings.claude_max_concurrent)
        self._active_count = 0
        self._recent_task_ids: OrderedDict[str, datetime] = OrderedDict()
        self._logs_dir = Path("logs")
        self._logs_dir.mkdir(exist_ok=True)

    @property
    def active_count(self) -> int:
        return self._active_count

    def _is_duplicate(self, task_id: str) -> bool:
        """Check if this task ID was recently processed."""
        if task_id in self._recent_task_ids:
            logger.info("Duplicate task detected: %s — skipping", task_id)
            return True
        return False

    def _record_task(self, task_id: str) -> None:
        """Record a task ID as processed, evicting oldest if at capacity."""
        self._recent_task_ids[task_id] = datetime.utcnow()
        if len(self._recent_task_ids) > _MAX_RECENT_TASKS:
            self._recent_task_ids.popitem(last=False)

    def _build_prompt(self, task: TaskData, project_name: str) -> str:
        """Build the prompt that will be passed to Claude Code."""
        parts = [
            "A new error ticket was created and needs investigation:\n",
            f"Task: {task.name}",
            f"Project: {project_name}",
            f"Priority: {task.priority}",
        ]
        if task.dueDate:
            parts.append(f"Due: {task.dueDate.isoformat()}")
        parts.append(f"\nError Description:\n{task.description or 'No description provided.'}")
        parts.append("\nPlease investigate this error and suggest a fix.")
        return "\n".join(parts)

    async def trigger(self, task: TaskData, project_name: str) -> bool:
        """Spawn Claude Code in the background to handle a task.

        Returns True if the task was accepted, False if duplicate.
        """
        if self._is_duplicate(task.id):
            return False

        self._record_task(task.id)

        # Fire-and-forget — run in background
        asyncio.create_task(self._run_claude(task, project_name))
        return True

    async def _run_claude(self, task: TaskData, project_name: str) -> None:
        """Acquire semaphore slot, run Claude Code, log output."""
        async with self._semaphore:
            self._active_count += 1
            log_file = self._logs_dir / f"{task.id}.log"
            prompt = self._build_prompt(task, project_name)

            logger.info(
                "Starting Claude Code for task %s (active: %d)",
                task.id,
                self._active_count,
            )

            try:
                work_dir = os.path.expanduser(self._settings.claude_work_dir)

                process = await asyncio.create_subprocess_exec(
                    "claude",
                    "--print",
                    prompt,
                    cwd=work_dir,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )

                stdout, stderr = await process.communicate()

                with open(log_file, "w") as f:
                    f.write(f"=== Task: {task.name} ===\n")
                    f.write(f"=== ID: {task.id} ===\n")
                    f.write(f"=== Timestamp: {datetime.utcnow().isoformat()} ===\n")
                    f.write(f"=== Exit Code: {process.returncode} ===\n\n")
                    f.write("--- PROMPT ---\n")
                    f.write(prompt)
                    f.write("\n\n--- STDOUT ---\n")
                    f.write(stdout.decode(errors="replace"))
                    if stderr:
                        f.write("\n\n--- STDERR ---\n")
                        f.write(stderr.decode(errors="replace"))

                if process.returncode == 0:
                    logger.info("Claude Code completed successfully for task %s", task.id)
                else:
                    logger.warning(
                        "Claude Code exited with code %d for task %s",
                        process.returncode,
                        task.id,
                    )

            except FileNotFoundError:
                logger.error(
                    "Claude CLI not found. Ensure 'claude' is installed and on PATH."
                )
            except Exception:
                logger.exception("Unexpected error running Claude Code for task %s", task.id)
            finally:
                self._active_count -= 1
