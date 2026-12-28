# Production image for the Net-Care API (deployed to Railway).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TRUSTED_IP_HEADER=X-Real-IP

# Railway's edge sets X-Real-IP itself. On another host, set TRUSTED_IP_HEADER
# to a header its proxy overwrites, or to nothing.

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

RUN useradd --create-home appuser && mkdir -p uploads && chown -R appuser /app
USER appuser

EXPOSE 8000

# Apply database migrations, then start the API on the port Railway assigns.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
