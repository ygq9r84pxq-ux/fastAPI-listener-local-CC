"""Tests for the Claude Code launcher service."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models import TaskData
from app.services.claude import ClaudeService


@pytest.fixture
def task() -> TaskData:
    return TaskData(
        id="test-task-001",
        projectId="proj-001",
        name="Test Error Task",
        description="ConnectionError: could not reach host",
        status="todo",
        priority="high",
    )


def test_build_prompt_includes_name_and_description(claude_service, task):
    """Prompt should contain the task name and description."""
    prompt = claude_service._build_prompt(task, "Test Project")
    assert "Test Error Task" in prompt
    assert "ConnectionError: could not reach host" in prompt
    assert "Test Project" in prompt
    assert "high" in prompt


def test_build_prompt_handles_none_description(claude_service):
    """Prompt should handle missing description gracefully."""
    task = TaskData(
        id="t1", projectId="p1", name="No desc", status="todo", priority="low"
    )
    prompt = claude_service._build_prompt(task, "Proj")
    assert "No description provided." in prompt


@pytest.mark.asyncio
async def test_duplicate_detection(claude_service, task):
    """Second trigger for the same task ID should return False."""
    with patch.object(claude_service, "_run_claude", new_callable=AsyncMock):
        first = await claude_service.trigger(task, "Proj")
        second = await claude_service.trigger(task, "Proj")

    assert first is True
    assert second is False


@pytest.mark.asyncio
async def test_trigger_spawns_run_claude(claude_service, task):
    """trigger() should create a background task for _run_claude."""
    with patch.object(claude_service, "_run_claude", new_callable=AsyncMock) as mock_run:
        result = await claude_service.trigger(task, "Proj")
        # Give the event loop a chance to schedule the task
        await asyncio.sleep(0.05)

    assert result is True
    mock_run.assert_called_once_with(task, "Proj")


@pytest.mark.asyncio
async def test_run_claude_calls_subprocess(claude_service, task):
    """_run_claude should invoke 'claude --print' with the prompt."""
    mock_process = MagicMock()
    mock_process.communicate = AsyncMock(return_value=(b"output", b""))
    mock_process.returncode = 0

    with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_process) as mock_exec:
        await claude_service._run_claude(task, "Test Project")

    mock_exec.assert_called_once()
    call_args = mock_exec.call_args
    assert call_args[0][0] == "claude"
    assert call_args[0][1] == "--print"
    assert "Test Error Task" in call_args[0][2]


@pytest.mark.asyncio
async def test_active_count_tracks_processes(claude_service, task):
    """active_count should increment during processing and decrement after."""
    assert claude_service.active_count == 0

    mock_process = MagicMock()
    mock_process.communicate = AsyncMock(return_value=(b"done", b""))
    mock_process.returncode = 0

    with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_process):
        await claude_service._run_claude(task, "Proj")

    assert claude_service.active_count == 0


@pytest.mark.asyncio
async def test_handles_claude_not_found(claude_service, task):
    """Should log error but not crash if claude CLI is not found."""
    with patch(
        "asyncio.create_subprocess_exec",
        new_callable=AsyncMock,
        side_effect=FileNotFoundError,
    ):
        # Should not raise
        await claude_service._run_claude(task, "Proj")

    assert claude_service.active_count == 0
