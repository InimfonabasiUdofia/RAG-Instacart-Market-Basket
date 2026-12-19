from datetime import datetime

from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator

DBT_PROJECT_DIR = "/opt/airflow/clickhouse_dbt"


with DAG(
    dag_id="inscart_data",
    start_date=datetime(2026, 10, 1),
    schedule="@daily",
    catchup=False,
    tags=["pipeline"],
) as dag:

    ingest = BashOperator(
        task_id="ingest",
        bash_command="cd /opt/airflow/ingest && python ingest.py",
    )

    clean_target = BashOperator(
        task_id="clean_target",
        bash_command=f"rm -rf {DBT_PROJECT_DIR}/target",
    )

    source_freshness = BashOperator(
        task_id="source_freshness",
        bash_command=(
            f"cd {DBT_PROJECT_DIR} "
            "&& dbt deps --profiles-dir . "
            "&& dbt source freshness --profiles-dir ."
        ),
        env={
            "DBT_PACKAGES_INSTALL_PATH": "/tmp/dbt_packages",
            "DBT_LOG_PATH": "/tmp/dbt_logs",
            "DBT_TARGET_PATH": "/tmp/dbt_target",
        },
        append_env=True,
    )
    build_dbt = BashOperator(
        task_id="dbt_run",
        bash_command=f"cd {DBT_PROJECT_DIR} && dbt run",
    )

    ingest >> clean_target >> source_freshness >> build_dbt