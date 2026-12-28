# The API and the daily job. Build from this folder: docker build apps/api
FROM python:3.14.11-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /srv
ENV PATH=/srv/.venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache --compile-bytecode
RUN apt-get update \
  && apt-get install --yes --no-install-recommends libatomic1 \
  && playwright install --with-deps --only-shell chromium \
  && rm -rf /var/lib/apt/lists/*

COPY app app

RUN useradd --no-create-home app
USER app
# Vercel sends requests to port 80, or to PORT if its settings have one.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-80}"]
