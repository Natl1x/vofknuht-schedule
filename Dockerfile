# syntax=docker/dockerfile:1
FROM python:3.13-slim AS builder

WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-ukr \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=5000 \
    DATABASE_PATH=/app/data/schedule.db \
    UPLOAD_FOLDER=/app/data/uploads \
    BACKUP_DIR=/backups

# A new named volume inherits these writable directory permissions.
RUN mkdir -p /app/data/uploads /backups && chown -R app:app /app/data /backups
COPY --chown=app:app main.py api.py models.py lesson_fields.py schedule_dates.py schedule_service.py schema.sql ./
COPY --chown=app:app templates ./templates
COPY --chown=app:app static ./static
COPY --chown=app:app docs/openapi.json ./docs/openapi.json
COPY --chown=app:app scripts ./scripts

USER app
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=2)" || exit 1
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--preload", \
     "--access-logfile", "-", "--error-logfile", "-", "main:app"]
