# syntax=docker/dockerfile:1.7
FROM python:3.11-slim AS builder

ENV POETRY_VERSION=1.8.5 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=1 \
    PIP_NO_CACHE_DIR=1

RUN pip install "poetry==${POETRY_VERSION}"

WORKDIR /app
COPY pyproject.toml poetry.lock README.md ./
RUN poetry install --only main --no-root

COPY catchi ./catchi
RUN poetry install --only main


FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    DATA_DIR=/data

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY catchi ./catchi
COPY scripts ./scripts
COPY pyproject.toml README.md ./

RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8080

# Default command runs the webapp; the bot service overrides this in compose.
CMD ["python", "-m", "catchi.entrypoint.webapp.main"]
