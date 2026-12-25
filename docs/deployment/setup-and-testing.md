# Setup, Deployment & Testing Guide

## Prerequisites
- Python 3.12+
- Node.js 20+ (tested on Node v22.14.0 / npm 10.9.2)
- Optional for production container deployment: Docker & Docker Compose (PostgreSQL 16 + Redis 7)

## 1. Environment Configuration
Copy `.env.example` to `.env` and replace placeholder secrets (`TRACE_JWT_SECRET`, `TRACE_CREDENTIAL_HMAC_PEPPER`) before deploying outside local development.

## 2. Backend Setup & Database Migrations
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite "psycopg[binary]" asyncpg greenlet alembic httpx pytest pytest-asyncio pyjwt bcrypt python-multipart websockets jsonschema email-validator ruff mypy mcp langchain-core langgraph

# Run Alembic migrations (SQLite local default, or set TRACE_DATABASE_SYNC_URL for PostgreSQL)
cd apps\api
..\..\.venv\Scripts\alembic.exe upgrade head

# Start FastAPI server on :8000
..\..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

## 3. Frontend Setup (`apps/console`)
```powershell
cd apps\console
npm install
npm run build
npm run dev
```
Open `http://localhost:5173` (or `:8000`) and sign in with the `TRACE_ADMIN_EMAIL` and `TRACE_ADMIN_PASSWORD` configured in your `.env` file.

## 4. Docker Compose (PostgreSQL + Redis + API + Console)
```bash
docker compose up --build
```

## 5. Running Tests & Quality Checks
```powershell
# Full Python test suite (Core, SDK, Adapters, MCP Proxy, Integrations, API E2E, Reference Agents, Attack Lab)
.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v

# Standalone Red Team Evaluation CLI
.\.venv\Scripts\python.exe attack-lab\runner\cli.py

# Linting & Type Checking
.\.venv\Scripts\ruff.exe check packages apps attack-lab reference-agents
.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp
```
