# Multi-stage build: Stage 1 (builder) — compile dependencies
FROM apache/airflow:2.9.0-python3.11 AS builder

WORKDIR /tmp

USER root

# LAYER 1: System dependencies (apt packages)
# Cached separately so Python-only changes don't invalidate
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# LAYER 2: Python dependencies (pip packages)
# Cached separately — rebuilds only when requirements.txt changes
COPY --chown=airflow:airflow airflow/requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --default-timeout=120 --retries 5 \
    -r /tmp/requirements.txt

# Stage 2 (runtime) — minimal final image
FROM apache/airflow:2.9.0-python3.11

WORKDIR /opt/airflow

USER root

# Install only runtime dependencies (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# Copy only the virtual environment from builder
COPY --from=builder --chown=airflow:airflow /opt/venv /opt/venv

# Set environment to use precompiled venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

EXPOSE 8080 8793

# Health check to verify Airflow can start
HEALTHCHECK --interval=15s --timeout=5s --retries=3 \
    CMD airflow info || exit 1

ENTRYPOINT ["airflow"]
