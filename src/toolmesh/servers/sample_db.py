from pathlib import Path
import sqlite3

SAMPLE_SCHEMA_SQL = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    plan TEXT NOT NULL,
    country TEXT NOT NULL
);

CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_usd REAL NOT NULL,
    in_stock INTEGER NOT NULL
);

CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    total_usd REAL NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

CUSTOMERS = [
    (1, "Acme Corp", "ops@acme.example", "enterprise", "US"),
    (2, "Northwind Labs", "team@northwind.example", "pro", "CA"),
    (3, "Solis Health", "it@solis.example", "enterprise", "UK"),
    (4, "Beacon Retail", "hello@beacon.example", "starter", "US"),
    (5, "Kestrel AI", "eng@kestrel.example", "pro", "DE"),
]

PRODUCTS = [
    (1, "Gateway Core", "platform", 499.0, 1),
    (2, "Audit Stream", "security", 199.0, 1),
    (3, "Edge Connector", "hardware", 149.0, 1),
    (4, "Policy Pack", "security", 99.0, 1),
    (5, "Legacy Adapter", "platform", 299.0, 0),
]

ORDERS = [
    (1, 1, 1, 2, 998.0, "shipped", "2026-10-01"),
    (2, 1, 2, 1, 199.0, "shipped", "2026-10-12"),
    (3, 2, 3, 3, 447.0, "processing", "2026-11-03"),
    (4, 3, 1, 1, 499.0, "shipped", "2026-11-10"),
    (5, 4, 4, 2, 198.0, "cancelled", "2026-11-14"),
    (6, 5, 2, 4, 796.0, "processing", "2026-11-28"),
]


def reset_sample_db(db_path: Path) -> None:
    """Create a fresh sample SQLite database for the read-only SQL MCP server."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SAMPLE_SCHEMA_SQL)
        conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", CUSTOMERS)
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", PRODUCTS)
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)", ORDERS)
        conn.commit()
    finally:
        conn.close()


def ensure_sample_db(db_path: Path) -> None:
    if not db_path.exists():
        reset_sample_db(db_path)
