# FastAPI Webhook Listener

A lightweight Python service that receives webhooks from a task management system and automatically triggers [Claude Code](https://docs.anthropic.com/en/docs/claude-code) to investigate and fix reported errors.

When a new error ticket is created on your project board, the webhook fires and this listener validates the request, extracts the error context (task name and description), and spawns Claude Code in the background to begin investigation — no manual triage needed.

## How It Works

```
Task Management System                    Your Linux Server
┌──────────────────┐        POST          ┌──────────────────────────────┐
│                  │     /webhook         │  FastAPI Webhook Listener    │
│  New ticket      │ ──────────────────►  │                              │
│  created         │   Bearer token       │  1. Validate auth token      │
│                  │                      │  2. Check event type         │
└──────────────────┘                      │  3. Spawn Claude Code (async)│
                                          │                              │
                                          │  ┌────────────────────────┐  │
                                          │  │ claude --print "..."   │  │
                                          │  │ (runs in background)   │  │
                                          │  └────────────────────────┘  │
                                          └──────────────────────────────┘
```

The listener returns `202 Accepted` immediately and runs Claude Code in the background, so the webhook sender never times out.

## Features

- **Bearer token authentication** — validates incoming webhooks against a configured secret
- **Event filtering** — only processes configured event types (default: `task.created`), ignores the rest
- **Async Claude Code execution** — spawns `claude --print` as a background subprocess, non-blocking
- **Concurrency control** — limits simultaneous Claude processes via semaphore (default: 3)
- **Duplicate detection** — in-memory LRU cache prevents reprocessing the same task
- **Per-task log files** — each Claude invocation logs prompt, stdout, and stderr to `logs/{task_id}.log`
- **Health endpoint** — `GET /health` returns uptime and active process count
- **Request tracing** — every response includes an `X-Request-ID` header
- **HTTP and HTTPS support** — toggle via environment variables
- **Graceful shutdown** — logs active Claude processes on SIGTERM/SIGINT
- **Structured logging** — timestamped logs to stdout

## Prerequisites

- **Linux** (Debian/Ubuntu or similar)
- **Python 3.9+**
- **Claude Code CLI** installed and on `PATH` ([installation guide](https://docs.anthropic.com/en/docs/claude-code))

```bash
# Install Python and venv (Debian/Ubuntu)
sudo apt update && sudo apt install -y python3 python3-pip python3-venv

# Verify Claude Code is available
claude --version
```

### Python Packages

| Package | Purpose |
|---|---|
| `fastapi` | Web framework for the webhook endpoint |
| `uvicorn[standard]` | ASGI server with uvloop and httptools |
| `pydantic` | Data validation for webhook payloads |
| `pydantic-settings` | Type-safe settings loaded from `.env` |
| `python-dotenv` | `.env` file loading |
| `httpx` | Async HTTP client (FastAPI TestClient dependency) |
| `pytest` | Test framework |
| `pytest-asyncio` | Async test support |

## Quick Start

```bash
# Clone the repository
git clone https://github.com/your-user/fastapi-webhook-listener.git
cd fastapi-webhook-listener

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
nano .env   # Set WEBHOOK_AUTH_TOKEN and CLAUDE_WORK_DIR at minimum

# Start the server
python3 main.py
```

The server starts on `http://0.0.0.0:8000` by default.

## Configuration

All configuration is done through a `.env` file. Copy `.env.example` to get started:

```bash
cp .env.example .env
```

### Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `WEBHOOK_AUTH_TOKEN` | **Yes** | — | Bearer token that incoming webhooks must provide |
| `CLAUDE_WORK_DIR` | No | `.` | Working directory where Claude Code runs (the project it should investigate) |
| `CLAUDE_MAX_CONCURRENT` | No | `3` | Maximum number of simultaneous Claude Code processes |
| `HOST` | No | `0.0.0.0` | Server bind address |
| `PORT` | No | `8000` | Server port |
| `USE_SSL` | No | `false` | Enable HTTPS (`true` or `false`) |
| `SSL_CERTFILE` | No | — | Path to SSL certificate file (required if `USE_SSL=true`) |
| `SSL_KEYFILE` | No | — | Path to SSL private key file (required if `USE_SSL=true`) |
| `ACCEPTED_EVENTS` | No | `task.created` | Comma-separated list of webhook event types to process |
| `LOG_LEVEL` | No | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

### Example `.env`

```env
WEBHOOK_AUTH_TOKEN=your-secret-bearer-token
CLAUDE_WORK_DIR=/home/deploy/projects/my-app
CLAUDE_MAX_CONCURRENT=3
HOST=0.0.0.0
PORT=8000
USE_SSL=false
ACCEPTED_EVENTS=task.created
LOG_LEVEL=INFO
```

### HTTPS Setup

To enable HTTPS, set the SSL variables in `.env`:

```env
USE_SSL=true
SSL_CERTFILE=/etc/ssl/certs/your-cert.pem
SSL_KEYFILE=/etc/ssl/private/your-key.pem
```

## API Endpoints

> **Important:** The webhook endpoint path is `/webhook`, not `/`. When configuring your task management system or n8n workflow, make sure the URL includes the full path — e.g. `http://your-server:8000/webhook`. Requests to `http://your-server:8000/` will return `404 Not Found`.

### `POST /webhook`

Receives a webhook payload from the task management system.

**Headers:**
- `Authorization: Bearer <your-token>` (required)

**Request body:**

```json
{
  "event": "task.created",
  "timestamp": "2026-02-11T11:10:52.249Z",
  "task": {
    "id": "8591d7bb-14fa-48f4-9cdb-5c1d19554514",
    "projectId": "0b8d283a-6e08-425c-b6e9-b1cb8ed62ffb",
    "name": "Workflow Error_fear and greed_id-9Mkvz8r0gLPB20Oy",
    "description": "NodeApiError: The connection cannot be established...",
    "status": "todo",
    "priority": "medium",
    "dueDate": "2026-02-16T11:10:52.209Z"
  },
  "projectName": "n8n Issue Tracker",
  "sectionName": null
}
```

**Responses:**

| Status | Body | When |
|---|---|---|
| `202` | `{"status": "processing", "task_id": "..."}` | Event accepted, Claude Code spawned |
| `202` | `{"status": "ignored", "event": "..."}` | Event type not in accepted list |
| `202` | `{"status": "duplicate", "task_id": "..."}` | Task already being processed |
| `401` | Unauthorized | Missing or invalid Bearer token |
| `422` | Validation error | Malformed request body |

### `GET /health`

Returns service health status.

**Response:**

```json
{
  "status": "ok",
  "uptime_seconds": 3621.45,
  "started_at": "2026-02-11T10:00:00",
  "active_claude_processes": 1
}
```

## Testing with curl

```bash
# Health check
curl http://localhost:8000/health

# Send a test webhook
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer your-secret-bearer-token" \
  -d '{
    "event": "task.created",
    "timestamp": "2026-02-11T11:10:52.249Z",
    "task": {
      "id": "test-001",
      "projectId": "proj-001",
      "name": "Test Error",
      "description": "ConnectionError: could not reach host",
      "status": "todo",
      "priority": "high"
    },
    "projectName": "My Project",
    "sectionName": null
  }'
```

## Running as a systemd Service

For production deployment on Linux:

```bash
sudo nano /etc/systemd/system/webhook-listener.service
```

```ini
[Unit]
Description=FastAPI Webhook Listener
After=network.target

[Service]
Type=simple
User=deploy
WorkingDirectory=/home/deploy/fastapi-webhook-listener
Environment=PATH=/home/deploy/fastapi-webhook-listener/venv/bin:/usr/bin
ExecStart=/home/deploy/fastapi-webhook-listener/venv/bin/python3 main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable webhook-listener
sudo systemctl start webhook-listener

# View logs
journalctl -u webhook-listener -f
```

## Running Tests

```bash
source venv/bin/activate
pytest -v
```

```
tests/test_auth.py::test_valid_token_passes              PASSED
tests/test_auth.py::test_missing_token_returns_401        PASSED
tests/test_auth.py::test_wrong_token_returns_401          PASSED
tests/test_auth.py::test_malformed_auth_header_rejected   PASSED
tests/test_claude.py::test_build_prompt_includes_name...  PASSED
tests/test_claude.py::test_build_prompt_handles_none...   PASSED
tests/test_claude.py::test_duplicate_detection            PASSED
tests/test_claude.py::test_trigger_spawns_run_claude      PASSED
tests/test_claude.py::test_run_claude_calls_subprocess    PASSED
tests/test_claude.py::test_active_count_tracks_processes  PASSED
tests/test_claude.py::test_handles_claude_not_found       PASSED
tests/test_health.py::test_health_returns_200             PASSED
tests/test_health.py::test_health_shows_zero_active...    PASSED
tests/test_webhook.py::test_accepted_event_returns_202    PASSED
tests/test_webhook.py::test_ignored_event_returns_202...  PASSED
tests/test_webhook.py::test_duplicate_task_returns_dup... PASSED
tests/test_webhook.py::test_invalid_body_returns_422      PASSED
tests/test_webhook.py::test_missing_task_description...   PASSED

18 passed
```

## Project Structure

```
.
├── main.py                 # Application entrypoint & Uvicorn runner
├── app/
│   ├── config.py           # Pydantic Settings (loads .env)
│   ├── models.py           # Pydantic models for webhook payload
│   ├── middleware.py       # Request logging middleware
│   ├── routes/
│   │   ├── webhook.py      # POST /webhook endpoint
│   │   └── health.py       # GET /health endpoint
│   └── services/
│       ├── auth.py         # Bearer token validation
│       └── claude.py       # Claude Code subprocess launcher
├── tests/                  # Pytest test suite
├── logs/                   # Per-task Claude Code output logs
├── design-log/             # Architecture decision records
├── .env.example            # Environment variable template
├── requirements.txt        # Python dependencies
└── CLAUDE.md               # AI assistant project context
```

## Logs

Each Claude Code invocation writes a log file to `logs/{task_id}.log` containing:

- Task name and ID
- Timestamp and exit code
- The full prompt sent to Claude
- Claude's stdout output
- Any stderr output

## License

MIT
