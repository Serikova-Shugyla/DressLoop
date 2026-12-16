-- DressLoop - tables added for the final exam (SQLite).
-- They are created automatically when the app starts (dressloop_exam.migrate, dressloop_ops.migrate_ops,
-- dressloop_final.migrate_final). This file is documentation; schema.sql has the 9 endterm tables.

-- Login and roles: customer, staff, manager
CREATE TABLE IF NOT EXISTS users(
    user_id      INTEGER PRIMARY KEY,
    username     TEXT UNIQUE NOT NULL,          -- clients: phone number
    pw_hash      TEXT NOT NULL,                 -- SHA-256 with salt
    role         TEXT NOT NULL,                 -- customer, staff, manager
    customer_id  INTEGER REFERENCES customers(customer_id)
);

-- Every payment (prepayment online or in the showroom, balance at pickup)
CREATE TABLE IF NOT EXISTS payments(
    payment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id   INTEGER REFERENCES bookings(booking_id),
    amount       INTEGER NOT NULL,
    kind         TEXT NOT NULL,                 -- prepayment, balance
    method       TEXT NOT NULL,                 -- Kaspi (test), Kaspi (showroom), Kaspi / cash
    status       TEXT NOT NULL,                 -- paid
    tx_id        TEXT,
    paid_at      TEXT NOT NULL
);

-- Supply chain: 20 suppliers (dresses, dry cleaners, couriers, packaging) with delivery days
CREATE TABLE IF NOT EXISTS suppliers(
    supplier_id     INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    type            TEXT NOT NULL,              -- dress, cleaner, courier, packaging
    phone           TEXT,
    lead_time_days  INTEGER NOT NULL
);

-- Stock of consumables (21 items) with reorder level
CREATE TABLE IF NOT EXISTS inventory_items(
    item_id        INTEGER PRIMARY KEY,
    name           TEXT UNIQUE NOT NULL,
    qty            INTEGER NOT NULL,
    reorder_level  INTEGER NOT NULL,
    supplier_id    INTEGER REFERENCES suppliers(supplier_id)
);

-- Purchase orders: created from a reorder suggestion; "received" adds stock or new dresses
CREATE TABLE IF NOT EXISTS purchase_orders(
    po_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id  INTEGER REFERENCES suppliers(supplier_id),
    item         TEXT NOT NULL,                 -- Dress or a consumable name
    category     TEXT, size TEXT,               -- for dresses
    qty          INTEGER NOT NULL,
    status       TEXT NOT NULL,                 -- ordered, received
    ordered_at   TEXT NOT NULL, expected_at TEXT NOT NULL, received_at TEXT
);

-- AI chatbot: every client question, the intent the model found and whether a human must answer
CREATE TABLE IF NOT EXISTS chat_log(
    chat_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id  INTEGER REFERENCES customers(customer_id),
    asked_at     TEXT NOT NULL,
    question     TEXT NOT NULL,
    intent       TEXT,                          -- order_status, return_how, delivery, price, deposit, cancel, sizes, greeting
    confidence   REAL,
    answered     INTEGER NOT NULL               -- 1 = bot answered, 0 = passed to a manager
);

-- Packing step of the order process
ALTER TABLE bookings ADD COLUMN packed_at TEXT;   -- NULL until staff press "Mark packed"

-- Demo clock: the date the data ends and how many days it was moved forward
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
