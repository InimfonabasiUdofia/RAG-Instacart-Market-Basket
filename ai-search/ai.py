import json
import os
import re

import clickhouse_connect
import pandas as pd
import sqlglot
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI
from sqlglot import exp

# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------
load_dotenv()

APP_TITLE = "Instacart Intelligence"
MODEL = os.getenv("AI_MODEL", "")
AI_ENDPOINT = os.getenv("AI_ENDPOINT", "")
AI_API_KEY = os.getenv("AI_API_KEY", "")

CH_HOST = os.getenv("CLICKHOUSE_HOST", "")
CH_PORT = "8443"
CH_USER = os.getenv("CLICKHOUSE_USER", "")
CH_PASSWORD = os.getenv("CLICKHOUSE_PASSWORD", "")
CH_DATABASE = os.getenv("CLICKHOUSE_DATABASE2", "Gold")

ALLOWED_TABLES = {"dim_products", "dim_order", "fact_orders"}
FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter,
    exp.Command, exp.Merge, exp.TruncateTable, exp.Grant, exp.Revoke,
)

EXAMPLE_QUESTIONS = {
    "Product insights": [
        "What are the top 10 most frequently added products?",
        "Which departments contain the most purchased products?",
        "Show the top 10 aisles by number of product purchases.",
    ],
    "Basket analysis": [
        "What is the distribution of order sizes?",
        "What are the most common products added first to a basket?",
        "Which products are most frequently purchased together?",
    ],
    "Customer patterns": [
        "What percentage of products are reordered?",
        "How does order volume vary by day of the week?",
        "At what hours are customers placing the most orders?",
        "Compare first orders with repeat orders.",
    ],
}

SCHEMA = """
INSTACART MARKET BASKET — CLICKHOUSE GOLD LAYER

Only use these three tables. Always qualify them with the Gold database.
Use ClickHouse SQL syntax.

TABLE: Gold.dim_products
Grain: One row per product.
- product_key UInt64: Product identifier.
- product_name String: Product name.
- department String: Product department.
- aisle String: Product aisle.

TABLE: Gold.dim_order
Grain: One row per order-product combination.
- order_key UInt64: Order identifier.
- product_key UInt64: Product identifier.
- reordered UInt8: 1 if the product was previously purchased, otherwise 0.
- add_to_cart_order UInt32: Position at which the product was added to the cart.

TABLE: Gold.fact_orders
Grain: One row per order.
- order_key UInt64: Order identifier.
- user_key UInt64: Customer identifier.
- order_number UInt32: Customer's order sequence.
- is_first_order UInt8: 1 if this is the customer's first order, otherwise 0.
- order_size_bucket String: Small, Medium, Large, or Very Large.
- order_day_of_the_week UInt8: Day of week (0–6).
- day_name String: Day name.
- order_hour_of_day UInt8: Hour of day (0–23).
- day_part String: Morning, Afternoon, Evening, or Night.
- is_weekend UInt8: 1 if weekend, otherwise 0.

RELATIONSHIPS
- Gold.dim_order.product_key = Gold.dim_products.product_key
- Gold.dim_order.order_key = Gold.fact_orders.order_key

QUERY RULES
1. Generate one read-only SELECT query.
2. Use only Gold.dim_products, Gold.dim_order and Gold.fact_orders.
3. Never invent tables or columns.
4. Use ClickHouse SQL syntax and COUNT() for record counts.
5. Join product-level purchase data through dim_order.
6. Join order-level information through order_key.
7. Cast join keys to UInt64 only if needed to resolve type mismatches.
8. Use clear, meaningful aliases.
9. Add LIMIT 100 or less for detail/grouped result sets. A single aggregate result may omit LIMIT.
10. Do not assume this dataset contains city, revenue, price, delivery, restaurant,
    cuisine or payment-method fields. Those fields are not in the available schema.
11. For products purchased together, use a self-join on dim_order.order_key and
    exclude matching product keys. Avoid counting a product paired with itself.
12. Return JSON only, in this format: {"sql": "SELECT ..."}
"""

SYSTEM_PROMPT = f"""
You are an expert ClickHouse SQL analyst for the Instacart Market Basket dataset.
Translate the user's business question into a correct SQL query.

Return a JSON object with exactly one key named "sql".
Do not include markdown fences or explanations.

{SCHEMA}
"""


# -------------------------------------------------------------------
# Page configuration and styling
# -------------------------------------------------------------------
st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }
    .stApp {
        background: #f6f8f7;
    }
    [data-testid="stHeader"] {
        background: rgba(246,248,247,0.92);
    }
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1450px;
    }
    .hero {
        background: linear-gradient(120deg, #102d25 0%, #174b3a 65%, #26734e 100%);
        padding: 30px 34px;
        border-radius: 20px;
        color: white;
        margin-bottom: 25px;
        box-shadow: 0 10px 28px rgba(16,45,37,.12);
    }
    .hero h1 {
        font-family: 'Manrope', sans-serif;
        font-size: 2rem;
        font-weight: 800;
        margin: 0 0 8px 0;
        color: white;
    }
    .hero p {
        color: #d8e9df;
        font-size: 1rem;
        margin: 0;
    }
    .section-label {
        color: #61736b;
        text-transform: uppercase;
        letter-spacing: .09em;
        font-size: .73rem;
        font-weight: 700;
        margin-bottom: 8px;
    }
    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid #e5ebe7;
        padding: 16px 18px;
        border-radius: 14px;
        box-shadow: 0 3px 12px rgba(20,50,35,.035);
    }
    div[data-testid="stMetric"] label {
        color: #64756d !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #173d2e;
        font-family: 'Manrope', sans-serif;
        font-weight: 800;
    }
    div.stButton > button {
        border-radius: 10px;
        border: 1px solid #dce6df;
        background: white;
        color: #234b38;
        font-weight: 600;
        min-height: 42px;
        text-align: left;
    }
    div.stButton > button:hover {
        border-color: #2d8055;
        color: #17633d;
        background: #f0f7f2;
    }
    .stTextInput input {
        border-radius: 11px;
    }
    .panel-note {
        color: #6c7b73;
        font-size: .88rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -------------------------------------------------------------------
# Connections and AI
# -------------------------------------------------------------------
def check_configuration():
    missing = []
    for name, value in {
        "AI_ENDPOINT": AI_ENDPOINT,
        "AI_API_KEY": AI_API_KEY,
        "AI_MODEL": MODEL,
        "CLICKHOUSE_HOST": CH_HOST,
        "CLICKHOUSE_USER": CH_USER,
        "CLICKHOUSE_PASSWORD": CH_PASSWORD,
    }.items():
        if not value:
            missing.append(name)
    return missing


@st.cache_resource
def get_ai_client():
    return OpenAI(
        base_url=AI_ENDPOINT,
        api_key=AI_API_KEY,
    )


@st.cache_resource
def get_connection():
    return clickhouse_connect.get_client(
        host=CH_HOST,
        port=CH_PORT,
        username=CH_USER,
        password=CH_PASSWORD,
        secure=True,
        database=CH_DATABASE,
        connect_timeout=15,
        send_receive_timeout=60,
    )


def generate_sql(question: str) -> str:
    response = get_ai_client().chat.completions.create(
        model=MODEL,
        temperature=1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("The AI returned an empty response.")

    payload = json.loads(content)
    sql = payload.get("sql")
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("The AI response did not contain a valid SQL query.")

    return sql.strip().rstrip(";")


def validate_sql(sql: str):
    """Allow one SELECT statement and only the three approved Gold tables."""
    cleaned = sql.strip()

    if not cleaned:
        return False, "The generated SQL is empty."

    # Reject multiple statements, comments and query separators.
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        return False, "Only a single SQL statement is allowed. Comments are not allowed."

    try:
        parsed = sqlglot.parse(cleaned, read="clickhouse")
    except sqlglot.errors.ParseError:
        return False, "The generated SQL could not be parsed as ClickHouse SQL."

    if len(parsed) != 1 or parsed[0] is None:
        return False, "Only one SQL statement is allowed."

    tree = parsed[0]

    # A SELECT with CTEs is accepted; write/DDL nodes are rejected.
    if not isinstance(tree, exp.Select):
        return False, "Only SELECT queries are allowed."

    for node_type in FORBIDDEN_NODES:
        if list(tree.find_all(node_type)):
            return False, "The query contains a prohibited SQL operation."

    tables = list(tree.find_all(exp.Table))
    if not tables:
        return False, "The query must read from an approved Gold table."

    for table in tables:
        table_name = (table.name or "").lower()
        database = (table.db or "").lower()

        if table_name not in ALLOWED_TABLES or database != "gold":
            return False, (
                "The query can only use Gold.dim_products, "
                "Gold.dim_order and Gold.fact_orders."
            )

    return True, ""


def run_query(sql: str) -> pd.DataFrame:
    return get_connection().query_df(sql)


# -------------------------------------------------------------------
# Sidebar
# -------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🛒 Instacart AI")
    st.caption("Market Basket Analytics")
    st.divider()

    st.markdown("### Explore your data")
    selected_question = None

    for group, questions in EXAMPLE_QUESTIONS.items():
        with st.expander(group, expanded=(group == "Product insights")):
            for question_text in questions:
                if st.button(
                    question_text,
                    key=f"example_{group}_{questions.index(question_text)}",
                    use_container_width=True,
                ):
                    selected_question = question_text

    if selected_question:
        st.session_state["question_input"] = selected_question

    st.divider()
    st.markdown("### Data sources")
    st.markdown(
        """
        - `Gold.dim_products`
        - `Gold.dim_order`
        - `Gold.fact_orders`
        """
    )
    st.caption("Read-only access · ClickHouse")
    st.divider()
    st.caption("AI-generated SQL should always be reviewed before execution.")


# -------------------------------------------------------------------
# Main page
# -------------------------------------------------------------------
st.markdown(
    """
    <div class="hero">
        <div class="section-label" style="color:#b8d9c5;">DATA INTELLIGENCE WORKSPACE</div>
        <h1>Instacart Market Basket Analytics</h1>
        <p>Ask business questions in plain English. Generate ClickHouse SQL and explore
        product purchases, customer ordering patterns and basket insights.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

missing_config = check_configuration()
if missing_config:
    st.error(
        "Configuration is incomplete. Add these variables to your .env file: "
        + ", ".join(missing_config)
    )
    st.info("Copy `.env.example` to `.env`, fill in your credentials, then restart Streamlit.")
    st.stop()

# Dataset overview cards (based on the tables in the user's Gold layer)
st.markdown('<div class="section-label">YOUR ANALYTICS WORKSPACE</div>', unsafe_allow_html=True)
metric_cols = st.columns(3)
metric_cards = [
    ("Product catalogue", "dim_products", "Product and category information"),
    ("Basket contents", "dim_order", "Products associated with each order"),
    ("Customer orders", "fact_orders", "Order timing and customer sequence"),
]
for col, (heading, table_name, description) in zip(metric_cols, metric_cards):
    with col:
        st.markdown(f"**{heading}**")
        st.markdown(f"`Gold.{table_name}`")
        st.caption(description)

st.divider()

st.markdown("### Ask your data")
st.markdown(
    '<p class="panel-note">Try questions about popular products, reorder rates, '
    'basket sizes, departments, aisles and ordering times.</p>',
    unsafe_allow_html=True,
)

with st.form("question_form", clear_on_submit=False):
    question = st.text_input(
        "Your question",
        key="question_input",
        placeholder="e.g. Which 10 products have the highest reorder count?",
        label_visibility="collapsed",
    )
    submitted = st.form_submit_button("Generate insights  →", type="primary", use_container_width=True)

if submitted:
    if not question.strip():
        st.warning("Enter a question to get started.")
    else:
        try:
            with st.spinner("Generating a ClickHouse query..."):
                sql = generate_sql(question)

            safe, reason = validate_sql(sql)
            if not safe:
                st.error(f"Query blocked: {reason}")
                st.code(sql, language="sql")
            else:
                with st.expander("View generated SQL", expanded=True):
                    st.code(sql, language="sql")

                with st.spinner("Querying your Instacart Gold tables..."):
                    result_df = run_query(sql)

                st.success(f"Query completed · {len(result_df):,} rows returned")

                if result_df.empty:
                    st.info("The query ran successfully but returned no rows.")
                else:
                    result_tab, chart_tab = st.tabs(["📋 Results", "📊 Visualize"])

                    with result_tab:
                        st.dataframe(
                            result_df,
                            use_container_width=True,
                            hide_index=True,
                        )
                        csv_data = result_df.to_csv(index=False).encode("utf-8")
                        st.download_button(
                            "Download results as CSV",
                            data=csv_data,
                            file_name="instacart_query_results.csv",
                            mime="text/csv",
                        )

                    with chart_tab:
                        numeric_cols = result_df.select_dtypes(include="number").columns.tolist()
                        category_cols = [
                            col for col in result_df.columns
                            if col not in numeric_cols
                        ]

                        if numeric_cols and category_cols:
                            x_col = st.selectbox("Category", category_cols)
                            y_col = st.selectbox("Measure", numeric_cols)
                            chart_df = result_df[[x_col, y_col]].dropna().head(30)
                            st.bar_chart(chart_df, x=x_col, y=y_col, use_container_width=True)
                        elif numeric_cols:
                            st.info("This result contains numeric values but no category column for a bar chart.")
                        else:
                            st.info("This result does not contain numeric columns to chart.")

        except Exception as exc:
            st.error(f"Something went wrong: {exc}")
            st.caption("Check your AI endpoint, model deployment, ClickHouse connection and generated SQL.")

st.divider()
st.caption("Instacart Market Basket Analytics · PyData · Streamlit · ClickHouse")
