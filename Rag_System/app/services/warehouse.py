
import clickhouse_connect

from app.config import settings


def get_clickhouse_client():

    return clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
        secure=settings.clickhouse_secure,
        database="Gold"
    )


def test_warehouse_connection():

    client = get_clickhouse_client()

    result = client.query("SELECT 1")

    return result.result_rows[0][0] == 1
