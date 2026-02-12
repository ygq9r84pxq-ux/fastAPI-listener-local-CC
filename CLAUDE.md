# CLAUDE.md

## Project Overview

FastAPI Listener — a Python web service built with FastAPI. Runs on Linux.

## Tech Stack

- **Platform:** Linux
- **Language:** Python 3.9+
- **Framework:** FastAPI
- **Server:** Uvicorn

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
├── design-log/             # Design log documents (methodology below)
│   └── index.md            # Design log index by category
├── .claude/rules/          # Claude Code rules
│   └── design-log.md       # Design log methodology rules
├── .env.example            # Environment variable template
├── requirements.txt        # Python dependencies
├── CLAUDE.md
└── README.md
```

## Prerequisites (Linux)

```bash
# Ensure Python 3.9+ is installed
python3 --version

# Install pip and venv if not present (Debian/Ubuntu)
sudo apt update && sudo apt install -y python3-pip python3-venv

# Ensure Claude Code CLI is installed and on PATH
claude --version
```

## Getting Started

```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your WEBHOOK_AUTH_TOKEN and CLAUDE_WORK_DIR
nano .env

# Run the development server (HTTP)
uvicorn main:app --reload

# Or run via main.py (respects .env for SSL config)
python3 main.py
```

## Running as a systemd Service

```bash
# Create a service file
sudo nano /etc/systemd/system/webhook-listener.service
```

```ini
[Unit]
Description=FastAPI Webhook Listener
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/fastAPI-listener
Environment=PATH=/path/to/fastAPI-listener/venv/bin:/usr/bin
ExecStart=/path/to/fastAPI-listener/venv/bin/python3 main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable webhook-listener
sudo systemctl start webhook-listener

# Check status / logs
sudo systemctl status webhook-listener
journalctl -u webhook-listener -f
```

## Development Guidelines

- Use type hints on all function signatures.
- Follow PEP 8 style conventions.
- Keep endpoint handlers thin — delegate business logic to separate modules.
- Use Pydantic models for request/response validation.
- Prefix internal/private functions with `_`.

## Testing

```bash
pytest
```

## Environment Variables

Store secrets and config in a `.env` file (never commit it). Use `python-dotenv` or FastAPI's `Settings` with Pydantic for loading.

## Design Log Methodology

This project follows the **Design-Log Methodology** ([source](https://github.com/yoavaa/design-log-methodology)). All significant features and architectural changes must go through the design log process.

### Core Principles

1. **Read Before You Write** — Check existing design logs before proposing changes.
2. **Design Before You Implement** — No production code until a design doc is created and approved.
3. **The Socratic Method** — Ask clarifying questions in design logs to surface edge cases before coding.
4. **Immutable History** — Once coding starts, the initial design section is frozen. Deviations go in an "Implementation Results" section.

### Workflow

1. Check `./design-log/index.md` for existing relevant designs.
2. Create a new design log in `./design-log/` with the structure:
   **Background → Problem → Questions & Answers → Design → Implementation Plan → Examples → Trade-offs → Verification Criteria**
3. Get approval before implementing.
4. Implement following the plan; write tests first.
5. Append "Implementation Results" section documenting deviations, test results, and adjustments.
6. Update `./design-log/index.md` with the new entry.

### Decision Framework

| Feedback Type | Action |
|---|---|
| Clarification | Answer directly |
| Bug report | Fix directly, or create design log if systemic |
| Feature request | Evaluate whether a design log is needed |
| Implementation issue | Append to existing design log |
| New feature / architectural change | Create new design log |
| Ambiguous request | Ask clarifying questions first |

Full rules are in `.claude/rules/design-log.md`.
