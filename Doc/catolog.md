# Instacart Data Catalog

## 1. Bronze Layer

### 1.1 products

**Description:** Raw product reference data containing product identifiers, names, and associated aisle and department identifiers.

| Column | Data Type | Description |
|---|---|---|
| `product_id` | Integer | Unique product identifier. |
| `product_name` | String | Product name. |
| `aisle_id` | Integer | Identifier linking the product to an aisle. |
| `department_id` | Integer | Identifier linking the product to a department. |

**Grain:** One record per product.

### 1.2 orders

**Description:** Raw customer order records containing order sequence, customer identification, ordering time, and previous order intervals.

| Column | Data Type | Description |
|---|---|---|
| `order_id` | Integer | Unique order identifier. |
| `user_id` | Integer | Customer identifier. |
| `eval_set` | String | Dataset partition or evaluation classification. |
| `order_number` | Integer | Sequential order number for a customer. |
| `order_dow` | Integer | Day of the week the order was placed (0–6). |
| `order_hour_of_day` | Integer | Hour the order was placed (0–23). |
| `days_since_prior_order` | Float / Nullable | Number of days since the customer's previous order. |

**Grain:** One record per order.

### 1.3 order_products

**Description:** Transactional bridge dataset connecting orders to purchased products, including cart position and reorder status.

| Column | Data Type | Description |
|---|---|---|
| `order_id` | Integer | Order identifier. |
| `product_id` | Integer | Product identifier. |
| `add_to_cart_order` | Integer | Sequence in which the product was added to the cart. |
| `reordered` | Integer / Boolean | Indicates whether the product was purchased previously (0 or 1). |

**Grain:** One record per order-product combination.

### 1.4 departments

**Description:** Product department reference data used to classify products into business categories.

| Column | Data Type | Description |
|---|---|---|
| `department_id` | Integer | Unique department identifier. |
| `department` | String | Department name. |

**Grain:** One record per department.

### 1.5 aisle

**Description:** Product aisle reference data used for more granular product classification.

| Column | Data Type | Description |
|---|---|---|
| `aisle_id` | Integer | Unique aisle identifier. |
| `aisle` | String | Aisle name. |

**Grain:** One record per aisle.

---

## 2. Silver Layer

### 2.1 products

**Description:** Cleaned and standardized product dataset. Product identifiers are converted to unsigned integers, product names are trimmed, and records with missing product identifiers or names are excluded.

| Column | Data Type | Description |
|---|---|---|
| `product_id` | UInt64 | Unique product identifier. |
| `product_name` | String | Standardized product name. |
| `aisle_id` | UInt32 | Associated aisle identifier. |
| `department_id` | UInt32 | Associated department identifier. |

**Grain:** One record per product.

### 2.2 orders

**Description:** Standardized customer order dataset containing normalized identifiers, order sequence, ordering time, and previous order intervals.

| Column | Data Type | Description |
|---|---|---|
| `order_id` | UInt64 | Unique order identifier. |
| `user_id` | UInt64 | Customer identifier. |
| `eval_set` | String | Dataset evaluation classification. |
| `order_number` | UInt32 | Sequential customer order number. |
| `order_dow` | UInt8 | Day of the week (0–6). |
| `order_hour_of_day` | UInt8 | Hour of order placement (0–23). |
| `days_since_prior_order` | Nullable(Float32) | Days since the previous order. |

**Grain:** One record per order.

### 2.3 order_products

**Description:** Cleaned order-product transaction dataset containing product purchase associations, cart positions, and reorder indicators.

| Column | Data Type | Description |
|---|---|---|
| `order_id` | Inherited from source | Order identifier. |
| `product_id` | Inherited from source | Product identifier. |
| `add_to_cart_order` | Inherited from source | Position of the product in the cart. |
| `reordered` | Inherited from source | Indicates whether the product was previously purchased. |

**Grain:** One record per order-product combination.

### 2.4 departments

**Description:** Standardized department lookup dataset containing department identifiers and trimmed department names.

| Column | Data Type | Description |
|---|---|---|
| `department_id` | UInt32 | Department identifier. |
| `department` | String | Department name. |

**Grain:** One record per department.

### 2.5 aisle

**Description:** Standardized aisle lookup dataset containing aisle identifiers and aisle names.

| Column | Data Type | Description |
|---|---|---|
| `aisle_id` | UInt32 | Aisle identifier. |
| `aisle` | String | Aisle name. |

**Grain:** One record per aisle.

---

## 3. Gold Layer

### 3.1 dim_products

**Description:** Product dimension enriched with department and aisle descriptions. Combines product attributes with their corresponding classification lookup tables.

| Column | Data Type | Description |
|---|---|---|
| `product_key` | UInt64 | Product identifier. |
| `product_name` | String | Product name. |
| `department` | String | Department to which the product belongs. |
| `aisle` | String | Aisle in which the product is classified. |

**Grain:** One record per product.

**Relationships:**
- `product_key` originates from Silver `products.product_id`.
- Product classification is resolved through `department_id` and `aisle_id`.

### 3.2 dim_order

**Description:** Order-product association model containing product-level purchasing behavior, including reorder status and cart position.

| Column | Data Type | Description |
|---|---|---|
| `order_key` | UInt64 | Unique order identifier. |
| `product_key` | UInt64 | Unique product identifier. |
| `reordered` | UInt8 | Indicates whether the customer previously purchased the product (0 = No, 1 = Yes). |
| `add_to_cart_order` | UInt32 | Position at which the product was added to the cart. |

**Grain:** One record per order-product combination.

**Relationships:**
- `order_key` → `orders.order_id`
- `product_key` → `dim_products.product_key`

### 3.3 fact_orders

**Description:** Enriched order dataset containing customer ordering behavior, order size classifications, and temporal attributes. The transformation calculates order size using the number of products associated with each order.

| Column | Data Type | Description |
|---|---|---|
| `order_key` | UInt64 | Order identifier. |
| `user_key` | UInt64 | Customer identifier. |
| `product_key` | UInt64 | Product identifier, if retained in the final model. |
| `order_number` | UInt32 | Sequential customer order number. |
| `is_first_order` | UInt8 | Indicates whether this is the customer's first order (1 = Yes, 0 = No). |
| `order_size_bucket` | String | Order size classification: Small, Medium, Large, or Very Large. |
| `order_day_of_the_week` | UInt8 | Numeric day of order placement (0–6). |
| `day_name` | String | Human-readable day name. |
| `order_hour_of_day` | UInt8 | Hour the order was placed (0–23). |
| `day_part` | String | Time classification: Morning, Afternoon, Evening, or Night. |
| `is_weekend` | UInt8 | Indicates whether the order occurred on a weekend (1 = Yes, 0 = No). |

**Grain:** Confirm against the final SQL. If `product_key` is retained from the order-products join, the grain is one row per order-product combination.



## 4. OBT Layer — One Big Table

### 4.1 obt_instacart

**Description:** Denormalized analytical table combining order-product transactions, customer ordering attributes, temporal information, product descriptions, and product classifications. Designed to support analytical queries without repeatedly joining multiple Gold models.

**Source Models:**
- `dim_order`
- `dim_products`
- `fact_orders`

| Column | Data Type | Description |
|---|---|---|
| `order_key` | UInt64 | Unique order identifier. |
| `product_key` | UInt64 | Product identifier. |
| `user_key` | UInt64 | Customer identifier. |
| `order_number` | UInt32 | Sequential order number for the customer. |
| `is_first_order` | UInt8 | Indicates whether this is the customer's first order (1 = Yes, 0 = No). |
| `order_size_bucket` | String | Classification of the number of products in the order. |
| `order_day_of_the_week` | UInt8 | Numeric day of order placement (0–6). |
| `day_name` | String | Human-readable day of the week. |
| `order_hour_of_day` | UInt8 | Hour the order was placed (0–23). |
| `day_part` | String | Time classification (Morning, Afternoon, Evening, Night). |
| `is_weekend` | UInt8 | Indicates whether the order was placed on a weekend (1 = Yes, 0 = No). |
| `reordered` | UInt8 | Indicates whether the product was previously purchased (0 = No, 1 = Yes). |
| `add_to_cart_order` | UInt32 | Position of the product in the cart. |
| `product_name` | String | Name of the purchased product. |
| `department` | String | Department to which the product belongs. |
| `aisle` | String | Aisle classification of the product. |

**Grain:** One record per order-product combination.

**Relationships:**
- `order_key` joins order-product records to order-level attributes.
- `product_key` joins order-product records to product descriptions.
- `user_key` identifies the customer associated with the order.

**Storage Configuration:**

| Property | Value |
|---|---|
| Materialization | Incremental |
| Incremental Strategy | Append |
| Storage Engine | MergeTree |
| Sorting Key | `(order_key, product_key)` |

---

## 5. Business Terminology

| Term | Definition |
|---|---|
| Reordered | A product previously purchased by the customer. |
| Basket | Collection of products within an order. |
| Order Size | Number of products associated with an order. |
| First Order | Customer's first recorded order. |
| Cart Position | Sequence in which products were added to a basket. |
| Department | Higher-level product classification. |
| Aisle | More specific product classification within a store. |
| Market Basket Analysis | Analysis of products frequently purchased together. |
| OBT | One Big Table; a denormalized dataset combining multiple related models. |
| Grain | The level of detail represented by each row in a table. |
| Dimension | Descriptive information used to analyze business activities. |
| Fact | A dataset containing measurable business events or transactions. |

---

## 6. Table Relationships

| Parent Table | Child Table | Join Key | Relationship |
|---|---|---|---|
| orders | order_products | order_id | One-to-many |
| products | order_products | product_id | One-to-many |
| departments | products | department_id | One-to-many |
| aisle | products | aisle_id | One-to-many |
| dim_order | obt_instacart | order_key | One-to-many |
| dim_products | obt_instacart | product_key | One-to-many |
| fact_orders | obt_instacart | order_key | Depends on source grain |