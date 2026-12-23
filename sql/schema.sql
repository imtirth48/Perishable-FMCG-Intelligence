-- FreshPulse V3 SQLite schema.
CREATE TABLE IF NOT EXISTS products (
 product_id TEXT PRIMARY KEY, product_name TEXT NOT NULL, category TEXT NOT NULL, brand TEXT,
 shelf_life_days INTEGER NOT NULL, selling_price REAL NOT NULL, cost_price REAL, pack_size INTEGER, unit TEXT
);
CREATE TABLE IF NOT EXISTS inventory (
 batch_id TEXT PRIMARY KEY, product_id TEXT NOT NULL, store_id TEXT NOT NULL,
 batch_qty INTEGER NOT NULL, received_date TEXT NOT NULL, expiry_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sales (
 sale_id INTEGER PRIMARY KEY, sale_date TEXT NOT NULL, store_id TEXT NOT NULL,
 product_id TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price REAL NOT NULL, promotion_flag INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS purchase_journey (
 journey_id INTEGER PRIMARY KEY, journey_date TEXT NOT NULL,
 intended_product_id TEXT NOT NULL, purchased_product_id TEXT NOT NULL, switch_reason TEXT, store_id TEXT
);
CREATE TABLE IF NOT EXISTS consumer_feedback (
 feedback_id INTEGER PRIMARY KEY, feedback_date TEXT NOT NULL, product_id TEXT NOT NULL,
 rating REAL NOT NULL, comment TEXT, sentiment TEXT, aspect TEXT
);
CREATE TABLE IF NOT EXISTS waste_events (
 waste_id INTEGER PRIMARY KEY AUTOINCREMENT, event_date TEXT NOT NULL, batch_id TEXT NOT NULL,
 product_id TEXT NOT NULL, store_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
 reason TEXT NOT NULL, unit_cost REAL NOT NULL, waste_cost REAL NOT NULL, notes TEXT
);
CREATE TABLE IF NOT EXISTS surplus_actions (
 action_id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, batch_id TEXT NOT NULL,
 product_id TEXT NOT NULL, store_id TEXT NOT NULL, action_type TEXT NOT NULL,
 quantity INTEGER NOT NULL CHECK(quantity > 0), discount_pct REAL DEFAULT 0,
 target_store TEXT, partner_id INTEGER, status TEXT NOT NULL DEFAULT 'Planned', notes TEXT
);
CREATE TABLE IF NOT EXISTS redistribution_partners (
 partner_id INTEGER PRIMARY KEY AUTOINCREMENT, partner_name TEXT NOT NULL,
 contact_person TEXT, phone TEXT, email TEXT, location TEXT NOT NULL,
 accepted_categories TEXT, capacity_units INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS redistribution_transactions (
 transaction_id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER NOT NULL,
 partner_id INTEGER NOT NULL, batch_id TEXT NOT NULL, product_id TEXT NOT NULL,
 store_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
 requested_at TEXT NOT NULL, scheduled_pickup TEXT, status TEXT NOT NULL DEFAULT 'Requested',
 delivered_at TEXT, notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(sale_date);
CREATE INDEX IF NOT EXISTS idx_sales_product ON sales(product_id);
CREATE INDEX IF NOT EXISTS idx_inventory_expiry ON inventory(expiry_date);
CREATE INDEX IF NOT EXISTS idx_waste_date ON waste_events(event_date);
CREATE INDEX IF NOT EXISTS idx_action_status ON surplus_actions(status);
CREATE INDEX IF NOT EXISTS idx_redist_status ON redistribution_transactions(status);
