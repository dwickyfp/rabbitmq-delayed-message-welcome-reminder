# Dockerfile
FROM python:3.11-slim

# Install system certs (needed for HTTPS to Resend) and curl for diagnostics
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl; \
    update-ca-certificates || true; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# non-root (opsional)
RUN useradd -m appuser
USER appuser

EXPOSE 8000
CMD ["python", "-m", "app.main"]