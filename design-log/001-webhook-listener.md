# Design Log #001 — Webhook Listener for Task Management

## Background

We need a FastAPI service that receives webhooks from a task management system (appears to be a project management tool, likely triggered via n8n workflows). When a new ticket is created on a specific board, the webhook fires and our listener should validate the request, extract the error context, and trigger Claude Code locally to investigate/fix the issue.

## Problem

There is no automated bridge between the task management system's "new ticket" events and local developer tooling. Errors surface as tickets but require manual triage. We want to automate the first response: when a ticket appears, Claude Code is invoked locally with the error context to begin investigation.

## Questions and Answers

1. **Q: What working directory should Claude Code be launched in?**
   A: Configurable via `.env` (`CLAUDE_WORK_DIR`). Confirmed by user.

2. **Q: Should we support webhook signature verification (`x-webhook-signature` header)?**
   A: No — Bearer token auth is sufficient for now. HMAC verification not needed.

3. **Q: Should Claude Code run synchronously (block the webhook response) or asynchronously (fire-and-forget)?**
   A: Async. Webhook senders expect a fast 2xx response. Claude Code runs in background.

4. **Q: What if multiple webhooks fire simultaneously?**
   A: Add concurrency limit via semaphore.

5. **Q: How should HTTP vs HTTPS be handled?**
   A: Via `.env` config: `USE_SSL=true/false`, `SSL_CERTFILE`, `SSL_KEYFILE`.

6. **Q: What event types should we handle besides `task.created`?**
   A: Only `task.created` for now. Extensible via comma-separated list in `.env`.

7. **Q: Should there be a health check endpoint?**
   A: Yes.

8. **Q: What is the actual POST body shape?**
   A: The sample is from the n8n webhook debug view. The actual HTTP POST body is the inner `body` object; headers arrive as HTTP headers.

## Design

### Architecture

```mermaid
flowchart LR
    A[Task Management System] -->|POST /webhook| B[FastAPI Listener]
    B -->|1. Validate Bearer token| C{Auth OK?}
    C -->|No| D[401 Unauthorized]
    C -->|Yes| G{Event = task.created?}
    G -->|No| H[200 OK - ignored]
    G -->|Yes| I[Spawn Claude Code subprocess]
    I -->|async| J[Claude Code CLI]
    B -->|GET /health| K[200 OK health response]
```

### File Structure

```
.
├── main.py                 # FastAPI app, startup, SSL config
├── app/
│   ├── __init__.py
│   ├── config.py           # Pydantic Settings (loads .env)
│   ├── models.py           # Pydantic models for webhook payload
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── webhook.py      # POST /webhook endpoint
│   │   └── health.py       # GET /health endpoint
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth.py         # Token + signature validation
│   │   └── claude.py       # Claude Code subprocess launcher
│   └── middleware.py       # Request logging middleware
├── tests/
│   ├── __init__.py
│   ├── conftest.py         # Fixtures, test client
│   ├── test_webhook.py     # Webhook endpoint tests
│   ├── test_auth.py        # Auth validation tests
│   └── test_claude.py      # Claude launcher tests
├── .env.example            # Template for environment variables
├── requirements.txt
└── CLAUDE.md
```

### Pydantic Models (`app/models.py`)

```python
class Task(BaseModel):
    id: str
    projectId: str
    name: str
    description: str | None = None
    status: str
    priority: str
    dueDate: datetime | None = None
    # ... other fields

class WebhookBody(BaseModel):
    event: str
    timestamp: datetime
    task: Task
    projectName: str
    sectionName: str | None = None

class WebhookPayload(BaseModel):
    headers: dict | None = None  # Only present in the sample wrapper
    body: WebhookBody
```

Note: The sample payload is wrapped in an array with `headers`, `params`, `query`, `body` at the top level. The actual webhook POST body we receive from the task management system is likely just the inner `body` object, with headers delivered as HTTP headers. But we should handle both shapes defensively.

### Config (`app/config.py`)

```python
class Settings(BaseSettings):
    # Auth
    webhook_auth_token: str          # Bearer token to validate
    webhook_secret: str = ""         # HMAC signature secret (optional)

    # Claude Code
    claude_work_dir: str = "."       # Working directory for Claude Code
    claude_max_concurrent: int = 3   # Max simultaneous Claude processes

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    use_ssl: bool = False
    ssl_certfile: str = ""
    ssl_keyfile: str = ""

    # Events
    accepted_events: str = "task.created"  # Comma-separated

    model_config = SettingsConfigDict(env_file=".env")
```

### Auth Service (`app/services/auth.py`)

- Validate `Authorization: Bearer <token>` against `WEBHOOK_AUTH_TOKEN`
- Optionally verify `x-webhook-signature` using HMAC-SHA256 with `WEBHOOK_SECRET` if configured

### Claude Launcher (`app/services/claude.py`)

- Spawn `claude` CLI as an async subprocess
- Pass a prompt constructed from task `name` and `description`
- Enforce concurrency limit via `asyncio.Semaphore`
- Log stdout/stderr to a file per task ID
- Prompt template:
  ```
  A new error ticket was created:

  Task: {task.name}
  Project: {projectName}
  Priority: {task.priority}
  Due: {task.dueDate}

  Error Description:
  {task.description}

  Please investigate this error and suggest a fix.
  ```

### Webhook Endpoint (`app/routes/webhook.py`)

- `POST /webhook`
- FastAPI dependency for auth validation
- Parse body → validate event → spawn Claude Code
- Return `202 Accepted` with `{ "status": "processing", "task_id": "..." }`

### Health Endpoint (`app/routes/health.py`)

- `GET /health`
- Returns `200` with uptime, active Claude processes count, version

## Implementation Plan

### Phase 1 — Project scaffolding
- Create directory structure (`app/`, `tests/`, etc.)
- `requirements.txt` with dependencies
- `.env.example` with all config vars
- `app/config.py` with Pydantic Settings

### Phase 2 — Models and auth
- `app/models.py` — Pydantic models for the webhook payload
- `app/services/auth.py` — Bearer token validation + optional HMAC signature check
- Tests for auth

### Phase 3 — Claude Code launcher
- `app/services/claude.py` — Async subprocess spawner with semaphore
- Tests for launcher (mocked subprocess)

### Phase 4 — Routes and middleware
- `app/routes/webhook.py` — Main webhook endpoint
- `app/routes/health.py` — Health check
- `app/middleware.py` — Request logging
- `main.py` — App assembly, SSL config, Uvicorn startup
- Integration tests

### Phase 5 — Polish
- Update `CLAUDE.md` with final structure and run instructions
- Verify end-to-end with a sample curl

## Examples

### ✅ Good: Webhook handling flow
```python
# Thin endpoint handler — delegates to services
@router.post("/webhook", status_code=202)
async def receive_webhook(
    payload: WebhookBody,
    auth: None = Depends(verify_auth),
):
    if payload.event not in settings.accepted_events_list:
        return {"status": "ignored", "event": payload.event}
    await claude_service.trigger(payload.task, payload.projectName)
    return {"status": "processing", "task_id": payload.task.id}
```

### ❌ Bad: Everything in one function
```python
@app.post("/webhook")
async def webhook(request: Request):
    body = await request.json()
    token = request.headers.get("authorization")
    if token != f"Bearer {os.getenv('TOKEN')}":  # raw os.getenv, no validation
        raise HTTPException(401)
    subprocess.run(["claude", body["task"]["description"]])  # sync, blocking, no sanitization
    return {"ok": True}
```

## Trade-offs

| Decision | Pros | Cons |
|---|---|---|
| Async subprocess for Claude | Non-blocking, fast webhook response | Need to track/limit concurrent processes |
| Semaphore concurrency limit | Prevents resource exhaustion | Tasks queue up if limit reached |
| HMAC signature verification | Strong security | Requires shared secret setup on both sides |
| Pydantic Settings for config | Type-safe, validated at startup | Slightly more boilerplate than raw `os.getenv` |
| Separate auth dependency | Reusable, testable | One more file |

## Suggested Improvements (beyond original requirements)

1. **Webhook signature verification (HMAC)** — The sample shows `x-webhook-signature`. We should verify it, not just the Bearer token.
2. **Structured logging** — Use Python `logging` with JSON format for production observability.
3. **Concurrency control** — Semaphore to cap concurrent Claude processes (default 3).
4. **Task log files** — Each Claude invocation writes to `logs/{task_id}.log` for audit trail.
5. **Health endpoint** — `GET /health` returns service status and active process count.
6. **Request ID middleware** — Tag each request with a unique ID for tracing.
7. **Graceful shutdown** — On SIGTERM, wait for running Claude processes to finish before exiting.
8. **Configurable accepted events** — Support comma-separated event list in `.env` for future flexibility.
9. **Duplicate detection** — Optional in-memory set of recently processed task IDs to prevent re-processing.

## Verification Criteria

1. `POST /webhook` with valid Bearer token and `task.created` event returns `202` and spawns Claude Code
2. `POST /webhook` with invalid token returns `401`
3. `POST /webhook` with wrong event type returns `200` with `"ignored"`
4. `POST /webhook` with invalid signature returns `403` (when signature verification enabled)
5. `GET /health` returns `200` with service info
6. Claude Code subprocess receives correct prompt with task name and description
7. Concurrent limit is enforced (4th task queues when limit is 3)
8. Server starts on HTTP or HTTPS based on `.env` config
9. All tests pass

---

## Implementation Results

### Test Results
18/18 tests passing:
- `test_auth.py` — 4 tests (valid token, missing token, wrong token, malformed header)
- `test_claude.py` — 7 tests (prompt building, duplicate detection, subprocess spawn, active count, error handling)
- `test_webhook.py` — 5 tests (accepted event, ignored event, duplicate, invalid body, missing description)
- `test_health.py` — 2 tests (200 response, zero active count)

### Deviations from Design

1. **HMAC signature verification removed** — Per user feedback, Bearer token auth is sufficient. Removed from architecture diagram, config, and auth service.
2. **Python 3.9 compatibility** — System Python is 3.9.6, not 3.11+. Changed `str | None` syntax to `Optional[str]` and `list[str]` to `List[str]` throughout.
3. **`create_app()` accepts optional `settings` param** — Added for testability. The factory can receive test settings directly, avoiding `.env` dependency in test runs.
4. **Settings dependency override** — `app.dependency_overrides[get_settings]` is set inside `create_app` to ensure all routes receive the correct settings instance.
5. **Auth status codes** — FastAPI's `HTTPBearer` returns `401` (not `403`) for missing/malformed auth. Tests updated to accept `401 or 403`.

### Improvements Implemented
- Structured logging with request IDs (middleware)
- Concurrency control (asyncio.Semaphore, default 3)
- Per-task log files (`logs/{task_id}.log`)
- Health endpoint (`GET /health`)
- Request ID middleware (`X-Request-ID` header)
- Graceful shutdown signal handling
- Configurable accepted events (comma-separated in `.env`)
- Duplicate task detection (in-memory, LRU with 1000 cap)

### Improvements NOT Implemented (per user decision)
- HMAC webhook signature verification

### Platform Migration
- Target platform changed to Linux. Documentation updated with:
  - Linux prerequisites (`apt` packages)
  - systemd service unit file for production deployment
  - Linux-style paths in `.env.example` (`/home/...`, `/etc/ssl/...`)
  - Linux-specific `.gitignore` entries (`*~`, `*.swp`, `*.swo`)
- No code changes required — all Python code is cross-platform
