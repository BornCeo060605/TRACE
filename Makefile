.PHONY: help install test lint typecheck api console redteam migrate

help:
	@echo "TRACE Platform Commands:"
	@echo "  make install    - Install Python packages in editable mode"
	@echo "  make migrate    - Run Alembic database migrations"
	@echo "  make api        - Start FastAPI backend on :8000"
	@echo "  make console    - Start React Console on :5173"
	@echo "  make test       - Run full Python test suite"
	@echo "  make lint       - Run Ruff linter"
	@echo "  make typecheck  - Run MyPy type checker"
	@echo "  make redteam    - Run Red Team adversarial evaluation runner"

install:
	.venv/Scripts/python -m pip install --no-deps --no-build-isolation -e packages/trace-core -e packages/trace-sdk -e packages/trace-adapters -e packages/trace-mcp -e packages/trace-integrations

migrate:
	cd apps/api && ../../.venv/Scripts/alembic upgrade head

api:
	cd apps/api && ../../.venv/Scripts/uvicorn app.main:app --reload --port 8000

console:
	cd apps/console && npm run dev

test:
	.venv/Scripts/pytest -v

lint:
	.venv/Scripts/ruff check packages apps attack-lab reference-agents

typecheck:
	.venv/Scripts/mypy packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp

redteam:
	.venv/Scripts/python -m attack_lab.runner.cli
