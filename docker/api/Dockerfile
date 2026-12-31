FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev libgomp1 curl postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# One lock file for the gateway, workers and shared ML helpers.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir --upgrade "setuptools>=78.1.1" "wheel>=0.46.2" "urllib3>=2.8.0"

COPY backend /app
COPY ml /app/ml
COPY config /app/config
COPY configs /app/configs
COPY reports /app/reports
COPY scripts /app/scripts
COPY docker/api/entrypoint.sh /usr/local/bin/aegis-entrypoint

RUN rm -rf /app/audit_anchors/* /app/uploads/* /app/*.db* && \
    chmod +x /usr/local/bin/aegis-entrypoint && \
    useradd --create-home --uid 10001 aegis && \
    mkdir -p /app/audit_anchors /app/uploads && \
    chown -R aegis:aegis /app
USER aegis

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health/live || exit 1

ENTRYPOINT ["/usr/local/bin/aegis-entrypoint"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
