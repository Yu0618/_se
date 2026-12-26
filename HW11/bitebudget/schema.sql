CREATE TABLE IF NOT EXISTS presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    vendor TEXT,
    category TEXT NOT NULL,
    default_price INTEGER NOT NULL,
    is_delivery INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    item_name TEXT NOT NULL,
    vendor TEXT,
    category TEXT NOT NULL,
    amount INTEGER NOT NULL,
    is_delivery INTEGER NOT NULL DEFAULT 0,
    delivery_fee INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS budgets (
    month TEXT PRIMARY KEY,
    monthly_limit INTEGER NOT NULL,
    daily_target INTEGER NOT NULL
);
