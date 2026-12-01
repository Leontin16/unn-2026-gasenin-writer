FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLITE_PATH=/data/litcabinet.sqlite3 \
    TELEGRAM_BASE_URL=https://api.telegram.org \
    TZ=UTC

WORKDIR /app
COPY bot /app/bot

RUN mkdir -p /data \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app app \
    && chown -R app:app /app /data

USER app
VOLUME ["/data"]
CMD ["python", "-m", "bot"]
