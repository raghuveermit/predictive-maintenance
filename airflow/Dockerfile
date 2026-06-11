FROM apache/airflow:3.2.1-python3.11 AS builder

WORKDIR /tmp

USER root


RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

USER airflow


COPY --chown=airflow:airflow airflow/requirements.txt /tmp/requirements.txt

RUN pip install --no-cache-dir --default-timeout=120 --retries 5 \
    -r /tmp/requirements.txt

FROM apache/airflow:3.2.1-python3.11

WORKDIR /opt/airflow

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

USER airflow

COPY --from=builder --chown=airflow:airflow /home/airflow/.local /home/airflow/.local

ENV PATH="/home/airflow/.local/bin:$PATH"
ENV PYTHONUNBUFFERED=1

EXPOSE 8080 

HEALTHCHECK --interval=15s --timeout=5s --retries=3 \
    CMD airflow info || exit 1

ENTRYPOINT ["airflow"]
