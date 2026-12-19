FROM apache/airflow:3.3.0-python3.12

ARG AIRFLOW_VERSION=3.3.0
ARG PYTHON_VERSION=3.12
ARG CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"

USER root
RUN mkdir -p /opt/dbt-venv && chown airflow:0 /opt/dbt-venv

USER airflow

# requirements.txt must NOT contain dbt-core or dbt-clickhouse
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir --constraint "${CONSTRAINT_URL}" -r /requirements.txt

# dbt in its own venv, with no Airflow constraints
RUN python -m venv /opt/dbt-venv \
    && /opt/dbt-venv/bin/pip install --no-cache-dir \
       "dbt-core~=1.9.4" \
       "dbt-clickhouse~=1.9.0"

ENV PATH="${PATH}:/opt/dbt-venv/bin"