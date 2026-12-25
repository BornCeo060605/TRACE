# Unified Production Dockerfile (Console SPA + FastAPI Control Plane + 8 Live Agents + AgentDojo)
FROM node:22-alpine AS console-builder
WORKDIR /build
COPY apps/console/package.json apps/console/package-lock.json* ./
RUN npm install
COPY apps/console ./
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM python:3.12-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

COPY packages /app/packages
COPY apps/api /app/apps/api
COPY reference-agents /app/reference-agents
COPY attack-lab /app/attack-lab
COPY scripts /app/scripts
COPY --from=console-builder /build/dist /app/apps/console/dist

RUN pip install --no-cache-dir --upgrade pip setuptools wheel

RUN pip install --no-cache-dir --prefer-binary \
    fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite \
    "psycopg[binary]" asyncpg greenlet alembic httpx "pyjwt[crypto]" cryptography bcrypt python-multipart \
    websockets jsonschema email-validator mcp langchain-core langgraph agentdojo

RUN pip install --no-cache-dir --no-deps --no-build-isolation \
    -e /app/packages/trace-core \
    -e /app/packages/trace-sdk \
    -e /app/packages/trace-adapters \
    -e /app/packages/trace-mcp \
    -e /app/packages/trace-integrations

ENV PYTHONPATH=/app/apps/api:/app/packages/trace-core:/app/packages/trace-sdk:/app/packages/trace-adapters:/app/packages/trace-mcp:/app/packages/trace-integrations:/app/reference-agents:/app/attack-lab
WORKDIR /app/apps/api

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
