FROM python:3.12-slim

WORKDIR /app

COPY packages/trace-core /app/packages/trace-core
COPY packages/trace-sdk /app/packages/trace-sdk
COPY packages/trace-adapters /app/packages/trace-adapters
COPY packages/trace-mcp /app/packages/trace-mcp
COPY packages/trace-integrations /app/packages/trace-integrations
COPY apps/api /app/apps/api

RUN pip install --no-cache-dir setuptools wheel && \
    pip install --no-cache-dir \
    fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite \
    "psycopg[binary]" asyncpg greenlet alembic httpx pyjwt bcrypt python-multipart \
    websockets jsonschema email-validator mcp langchain-core langgraph && \
    pip install --no-cache-dir --no-deps --no-build-isolation \
    -e /app/packages/trace-core \
    -e /app/packages/trace-sdk \
    -e /app/packages/trace-adapters \
    -e /app/packages/trace-mcp \
    -e /app/packages/trace-integrations

ENV PYTHONPATH=/app/apps/api:/app/packages/trace-core:/app/packages/trace-sdk:/app/packages/trace-adapters:/app/packages/trace-mcp:/app/packages/trace-integrations
WORKDIR /app/apps/api

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
