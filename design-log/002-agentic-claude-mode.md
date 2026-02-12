# Design Log #002 — Switch Claude Code to Agentic Mode

## Background

The current implementation (`app/services/claude.py`) invokes Claude Code with `claude --print`, which runs in **print-only mode** — Claude reads the codebase for context but only outputs text. It cannot edit files, run commands, or take any actions. This was a safe starting point for validating the webhook pipeline end-to-end.

For production use, we need Claude Code to actually **investigate and fix** the errors described in tickets — editing files, running tests, and committing changes.

## Problem

`claude --print` produces analysis text but makes no changes to the codebase. A human must still read the log output and manually apply suggestions. This defeats the goal of automated first-response to error tickets.

## Questions and Answers

1. **Q: Which Claude Code CLI mode should we use?**
   A: <!-- TODO: decide -->
   Options:
   - `claude --dangerously-skip-permissions` — fully autonomous, no approval prompts. Simple but no guardrails.
   - `claude` (default interactive) — requires a TTY for permission prompts, not suitable for headless/background subprocess.
   - `claude --allowedTools` — selective tool permissions (e.g. allow file edits but not bash). Good middle ground.

2. **Q: Should Claude be allowed to run arbitrary bash commands?**
   A: <!-- TODO: decide — this is the main security question -->

3. **Q: Should Claude be allowed to commit/push changes?**
   A: <!-- TODO: decide -->

4. **Q: How do we handle permission prompts in a headless environment?**
   A: `--dangerously-skip-permissions` bypasses all prompts. Alternatively, `--allowedTools` can pre-approve specific tools so no prompts are needed for those.

5. **Q: Should we change the prompt to give Claude more actionable instructions?**
   A: Likely yes. The current prompt says "investigate and suggest a fix" — for agentic mode it should say "investigate and fix" with explicit instructions on what actions to take (e.g., run tests, create a branch, commit).

6. **Q: Should Claude work on a branch to avoid breaking main?**
   A: <!-- TODO: decide -->

7. **Q: How do we report results back (e.g., PR link, status update to task system)?**
   A: <!-- TODO: decide — out of scope for this design log? -->

## Design

### CLI Invocation Change

Current:
```python
process = await asyncio.create_subprocess_exec(
    "claude",
    "--print",
    prompt,
    cwd=work_dir,
    ...
)
```

Proposed (option A — full autonomy):
```python
process = await asyncio.create_subprocess_exec(
    "claude",
    "--dangerously-skip-permissions",
    "--print",
    prompt,
    cwd=work_dir,
    ...
)
```

Proposed (option B — scoped permissions):
```python
process = await asyncio.create_subprocess_exec(
    "claude",
    "--allowedTools", "Edit,Write,Read,Glob,Grep,Bash",
    "--print",
    prompt,
    cwd=work_dir,
    ...
)
```

> Note: `--print` with `--dangerously-skip-permissions` means Claude runs agentic (can use tools) but only outputs the final text result. Use `--output-format json` or `--verbose` if we need structured output with tool-use details.

### Prompt Upgrade

The prompt should shift from passive ("suggest a fix") to active ("fix the issue"):

```
A new error ticket requires investigation and resolution:

Task: {task.name}
Project: {project_name}
Priority: {task.priority}
Due: {task.dueDate}

Error Description:
{task.description}

Instructions:
1. Investigate the error in the codebase.
2. Implement a fix.
3. Run the existing test suite to verify the fix doesn't break anything.
4. Summarize what you found and what you changed.
```

### Configuration

Add to `.env` / `Settings`:

```
CLAUDE_MODE=print|agentic                # default: print (current behavior)
CLAUDE_ALLOWED_TOOLS=Edit,Write,Bash     # only used if mode=agentic
```

This lets us toggle between safe print-only mode and agentic mode without code changes.

## Implementation Plan

### Phase 1 — Config extension
- Add `CLAUDE_MODE` and `CLAUDE_ALLOWED_TOOLS` to `app/config.py`
- Add to `.env.example`

### Phase 2 — Update Claude launcher
- Modify `_build_prompt()` to use the new action-oriented prompt when mode is `agentic`
- Modify `_run_claude()` to build the correct CLI args based on `CLAUDE_MODE`
- Keep `--print` mode as default / fallback

### Phase 3 — Update tests
- Add tests for new CLI arg construction
- Test both `print` and `agentic` prompt variants
- Mock subprocess to verify correct flags are passed

### Phase 4 — Safety guardrails (if scoped permissions chosen)
- Define a sensible default `CLAUDE_ALLOWED_TOOLS` set
- Document which tools are permitted and why

## Trade-offs

| Decision | Pros | Cons |
|---|---|---|
| `--dangerously-skip-permissions` | Simple, fully autonomous | No guardrails — Claude can run any command |
| `--allowedTools` scoping | Granular control over what Claude can do | More config to manage, may block Claude from completing tasks |
| Config toggle (`print` vs `agentic`) | Easy rollback, safe default | Two code paths to maintain |
| Action-oriented prompt | Claude takes action instead of just reporting | Changes may be incorrect and need review |
| Branch-per-task workflow | Isolates changes, enables PR review | Adds git workflow complexity |

## Verification Criteria

1. When `CLAUDE_MODE=agentic`, Claude Code is invoked with permission flags (not just `--print`)
2. When `CLAUDE_MODE=print`, behavior is unchanged from current implementation
3. The prompt instructs Claude to take action (not just suggest)
4. CLI args are correctly constructed and logged
5. Existing tests still pass
6. New tests cover both modes
