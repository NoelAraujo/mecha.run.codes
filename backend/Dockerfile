FROM python:3.14-slim@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b
COPY --from=ghcr.io/astral-sh/uv:0.11.21@sha256:ff07b86af50d4d9391d9daf4ff89ce427bc544f9aae87057e69a1cc0aa369946 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY . .
ENV HOME=/tmp
USER 10001
CMD ["/app/.venv/bin/gunicorn", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "--access-logformat", "%(m)s %(U)s %(s)s %(D)s", "--threads", "2", "--keep-alive", "15", "config.wsgi:application"]
