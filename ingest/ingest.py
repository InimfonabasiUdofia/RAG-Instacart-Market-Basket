import os
import time

import psycopg2
import clickhouse_connect
from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    val = os.getenv(name)
    if not val:
        raise RuntimeError(f"Missing required env var: {name}")
    return val
# ---------- Config ----------

PG_CONFIG = {
    "host": _require("PG_HOST"),
    "port": int(os.getenv("PG_PORT", "5432")),
    "dbname": _require("PG_DBNAME"),
    "user": _require("PG_USER"),
    "password": _require("PG_PASSWORD"),
    "sslmode": os.getenv("PG_SSLMODE", "require"),
}

CH_CONFIG = {
    "host": _require("CH_HOST"),
    "port": int(os.getenv("CH_PORT", "8443")),
    "username": os.getenv("CH_USERNAME", "default"),
    "password": _require("CH_PASSWORD"),
    "secure": os.getenv("CH_SECURE", "true").lower() == "true",
}

BATCH_SIZE = 200_000

# key = column used as the watermark for incremental loads
TABLES = {
    "aisles":         {"key": "aisle_id",      "cols": ["aisle_id", "aisle"]},
    "departments":    {"key": "department_id", "cols": ["department_id", "department"]},
    "products":       {"key": "product_id",    "cols": ["product_id", "product_name", "aisle_id", "department_id"]},
    "orders":         {"key": "order_id",      "cols": ["order_id", "user_id", "eval_set", "order_number",
                                                        "order_dow", "order_hour_of_day", "days_since_prior_order"]},
    "order_products": {"key": "order_id",      "cols": ["order_id", "product_id", "add_to_cart_order",
                                                        "reordered", "dataset_split"]},
}


def get_watermark(ch, table):
    res = ch.query(
        "SELECT argMax(last_value, updated_at) FROM bronze._watermark WHERE table_name = {t:String}",
        parameters={"t": table},
    )
    return int(res.result_rows[0][0] or 0)


def remove_partial_load(ch, table, key, watermark):
    """If a previous run crashed midway, delete rows above the watermark so reruns don't duplicate."""
    leftover = ch.query(f"SELECT count() FROM bronze.{table} WHERE {key} > {watermark}").result_rows[0][0]
    if leftover:
        print(f"  Removing {leftover:,} leftover rows from an unfinished run")
        ch.command(f"ALTER TABLE bronze.{table} DELETE WHERE {key} > {watermark} SETTINGS mutations_sync = 1")


def load_table(pg_conn, ch, table, cfg, batch_id):
    key, cols = cfg["key"], cfg["cols"]
    key_idx = cols.index(key)

    watermark = get_watermark(ch, table)
    print(f"\n{table}: loading rows where {key} > {watermark:,}")
    remove_partial_load(ch, table, key, watermark)

    sql = f"SELECT {', '.join(cols)} FROM instacart.{table} WHERE {key} > %s"
    cursor = pg_conn.cursor(name=f"cur_{table}")      # server-side cursor: streams, low memory
    cursor.itersize = BATCH_SIZE
    cursor.execute(sql, (watermark,))

    total, new_max = 0, watermark
    while True:
        rows = cursor.fetchmany(BATCH_SIZE)
        if not rows:
            break

        batch_max = max(r[key_idx] for r in rows)
        new_max = max(new_max, batch_max)

        data = [tuple(r) + (batch_id,) for r in rows]
        ch.insert(f"bronze.{table}", data, column_names=cols + ["_batch_id"])

        total += len(rows)
        print(f"  inserted {total:,} rows")

    cursor.close()

    if total > 0:
        ch.insert("bronze._watermark", [[table, new_max]], column_names=["table_name", "last_value"])
        print(f"  done: {total:,} rows, watermark -> {new_max:,}")
    else:
        print("  nothing new to load")

    return total


def main():
    pg_conn = ch = None
    try:
        print("Connecting...")
        pg_conn = psycopg2.connect(**PG_CONFIG)
        ch = clickhouse_connect.get_client(**CH_CONFIG)
        print("Connected to PostgreSQL and ClickHouse")

        batch_id = int(time.time())

        for table, cfg in TABLES.items():
            load_table(pg_conn, ch, table, cfg, batch_id)

        print("\nBRONZE ROW COUNTS")
        for table in TABLES:
            n = ch.query(f"SELECT count() FROM bronze.{table}").result_rows[0][0]
            print(f"  {table}: {n:,}")

    except Exception as e:
        print(f"\nERROR: {e}")
        raise
    finally:
        if pg_conn:
            pg_conn.close()
        if ch:
            ch.close()


main()