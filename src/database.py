"""SQLite storage, schema migrations and retailer operational workflows."""
from __future__ import annotations

from pathlib import Path
import sqlite3
from contextlib import contextmanager
from datetime import datetime
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "perishable_fmcg.db"

TABLE_COLUMNS = {
    "products": ["product_id","product_name","category","brand","shelf_life_days","selling_price","cost_price","pack_size","unit"],
    "inventory": ["batch_id","product_id","store_id","batch_qty","received_date","expiry_date"],
    "sales": ["sale_id","sale_date","store_id","product_id","quantity","unit_price","promotion_flag"],
    "purchase_journey": ["journey_id","journey_date","intended_product_id","purchased_product_id","switch_reason","store_id"],
    "consumer_feedback": ["feedback_id","feedback_date","product_id","rating","comment","sentiment","aspect"],
    "waste_events": ["waste_id","event_date","batch_id","product_id","store_id","quantity","reason","unit_cost","waste_cost","notes"],
    "surplus_actions": ["action_id","created_at","batch_id","product_id","store_id","action_type","quantity","discount_pct","target_store","partner_id","status","notes"],
    "redistribution_partners": ["partner_id","partner_name","contact_person","phone","email","location","accepted_categories","capacity_units","active"],
    "redistribution_transactions": ["transaction_id","action_id","partner_id","batch_id","product_id","store_id","quantity","requested_at","scheduled_pickup","status","delivered_at","notes"],
}

SCHEMA = """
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
"""

@contextmanager
def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def _apply_seeded_completed_movements(conn):
    """Make demo stock agree with already-completed sample actions."""
    completed = conn.execute(
        """SELECT batch_id,quantity FROM surplus_actions
           WHERE status='Completed' AND action_type IN ('Markdown','Transfer')"""
    ).fetchall()
    delivered = conn.execute(
        """SELECT batch_id,quantity FROM redistribution_transactions WHERE status='Delivered'"""
    ).fetchall()
    written_off = conn.execute(
        "SELECT batch_id,quantity FROM waste_events"
    ).fetchall()
    # In the bundled demo, operational events are seeded once into a fresh database only.
    for batch_id, quantity in completed + delivered + written_off:
        conn.execute("UPDATE inventory SET batch_qty=MAX(batch_qty-?,0) WHERE batch_id=?", (int(quantity),batch_id))
        conn.execute("DELETE FROM inventory WHERE batch_id=? AND batch_qty<=0", (batch_id,))

def _seed_operational_demo(conn):
    from .demo_data import build_operational_demo
    frames = build_operational_demo()
    action_table_was_empty = conn.execute("SELECT COUNT(*) FROM surplus_actions").fetchone()[0] == 0
    for table, frame in frames.items():
        if conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0:
            frame.to_sql(table, conn, if_exists="append", index=False)
    if action_table_was_empty:
        _apply_seeded_completed_movements(conn)

def initialize_database():
    """Create tables and safely add missing operational tables to an existing V2 database."""
    from .demo_data import build_demo_frames
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if product_count == 0:
            for table, frame in build_demo_frames().items():
                frame.to_sql(table, conn, if_exists="append", index=False)
        _seed_operational_demo(conn)

def load_table(table: str) -> pd.DataFrame:
    if table not in TABLE_COLUMNS:
        raise ValueError(f"Unsupported table: {table}")
    with get_connection() as conn:
        return pd.read_sql_query(f"SELECT * FROM {table}", conn)

def next_id(table: str, id_column: str) -> int:
    if table not in TABLE_COLUMNS or id_column not in TABLE_COLUMNS[table]:
        raise ValueError("Invalid identifier")
    with get_connection() as conn:
        value = conn.execute(f"SELECT COALESCE(MAX({id_column}),0)+1 FROM {table}").fetchone()[0]
    return int(value)

def add_waste_event(batch_id, quantity, reason, event_date=None, notes=""):
    with get_connection() as conn:
        row = conn.execute(
            """SELECT i.product_id,i.store_id,i.batch_qty,p.cost_price
               FROM inventory i JOIN products p ON p.product_id=i.product_id
               WHERE i.batch_id=?""", (batch_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Selected batch was not found.")
        product_id, store_id, available, unit_cost = row
        quantity = int(quantity)
        if quantity <= 0 or quantity > available:
            raise ValueError(f"Quantity must be between 1 and current batch stock ({available}).")
        unit_cost = float(unit_cost or 0)
        if event_date is None:
            date_text = datetime.now().date().isoformat()
        elif hasattr(event_date, "isoformat"):
            date_text = event_date.isoformat()
        else:
            date_text = str(event_date)
        conn.execute(
            """INSERT INTO waste_events(event_date,batch_id,product_id,store_id,quantity,reason,unit_cost,waste_cost,notes)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (date_text,batch_id,product_id,store_id,quantity,reason,unit_cost,unit_cost*quantity,notes)
        )
        conn.execute("UPDATE inventory SET batch_qty=batch_qty-? WHERE batch_id=?", (quantity,batch_id))
        conn.execute("DELETE FROM inventory WHERE batch_id=? AND batch_qty<=0", (batch_id,))
    return True

def create_surplus_action(batch_id, quantity, action_type, discount_pct=0, target_store="", partner_id=None, notes=""):
    allowed = {"Markdown","Transfer","Donation"}
    if action_type not in allowed:
        raise ValueError("Unsupported surplus action.")
    quantity = int(quantity)
    with get_connection() as conn:
        row = conn.execute(
            """SELECT i.product_id,i.store_id,i.batch_qty,p.category,i.expiry_date
               FROM inventory i JOIN products p ON p.product_id=i.product_id
               WHERE i.batch_id=?""", (batch_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Selected batch was not found.")
        product_id, store_id, available, category, expiry_date = row
        if quantity <= 0 or quantity > available:
            raise ValueError(f"Quantity must be between 1 and current batch stock ({available}).")
        if action_type == "Donation":
            if not partner_id:
                raise ValueError("Select an active redistribution partner for a donation.")
            partner = conn.execute(
                "SELECT accepted_categories,active FROM redistribution_partners WHERE partner_id=?",
                (int(partner_id),)
            ).fetchone()
            if partner is None or int(partner[1]) != 1:
                raise ValueError("Selected redistribution partner is not active.")
            accepted = [x.strip().casefold() for x in str(partner[0] or "").split(",") if x.strip()]
            if category.casefold() not in accepted:
                raise ValueError(f"The selected partner does not list {category} as an accepted category.")
            if pd.to_datetime(expiry_date).date() < datetime.now().date():
                raise ValueError("Expired stock cannot be allocated for donation.")
            capacity_row = conn.execute(
                """SELECT capacity_units FROM redistribution_partners WHERE partner_id=?""",
                (int(partner_id),)
            ).fetchone()
            capacity = int(capacity_row[0] or 0)
            committed = conn.execute(
                """SELECT COALESCE(SUM(quantity),0) FROM redistribution_transactions
                   WHERE partner_id=? AND status IN ('Requested','Scheduled','Picked up')""",
                (int(partner_id),)
            ).fetchone()[0]
            if capacity > 0 and int(committed) + quantity > capacity:
                raise ValueError("The partner's remaining indicated capacity is too low for this donation.")
        cursor = conn.execute(
            """INSERT INTO surplus_actions(created_at,batch_id,product_id,store_id,action_type,quantity,
                 discount_pct,target_store,partner_id,status,notes)
               VALUES(?,?,?,?,?,?,?,?,?,'Planned',?)""",
            (datetime.now().isoformat(timespec="seconds"),batch_id,product_id,store_id,action_type,
             quantity,float(discount_pct or 0),target_store or None,partner_id,None if False else notes)
        )
        action_id = cursor.lastrowid
        if action_type == "Donation":
            conn.execute(
                """INSERT INTO redistribution_transactions(action_id,partner_id,batch_id,product_id,store_id,
                     quantity,requested_at,status,notes)
                   VALUES(?,?,?,?,?,?,?,'Requested',?)""",
                (action_id,partner_id,batch_id,product_id,store_id,quantity,
                 datetime.now().isoformat(timespec="seconds"),notes)
            )
    return int(action_id)

def update_surplus_action(action_id, new_status):
    if new_status not in {"Planned","Completed","Cancelled"}:
        raise ValueError("Invalid action status.")
    with get_connection() as conn:
        row = conn.execute(
            """SELECT batch_id,quantity,status,action_type,target_store
               FROM surplus_actions WHERE action_id=?""",
            (int(action_id),)
        ).fetchone()
        if row is None:
            raise ValueError("Action not found.")
        batch_id, quantity, old_status, action_type, target_store = row
        if old_status == "Completed" and new_status != "Completed":
            raise ValueError("Completed actions cannot be reversed.")
        if action_type == "Donation" and new_status == "Completed":
            raise ValueError("Complete donations from the Redistribution page after handover is confirmed.")
        if old_status != "Completed" and new_status == "Completed":
            batch = conn.execute(
                "SELECT batch_qty,product_id,expiry_date FROM inventory WHERE batch_id=?",
                (batch_id,)
            ).fetchone()
            if batch is None or batch[0] < quantity:
                raise ValueError("Not enough stock remains in the batch to complete this action.")
            available, product_id, expiry_date = batch
            if action_type == "Transfer" and not str(target_store or "").strip():
                raise ValueError("A destination store is required to complete a transfer.")
            conn.execute(
                "UPDATE inventory SET batch_qty=batch_qty-? WHERE batch_id=?",
                (quantity,batch_id)
            )
            conn.execute("DELETE FROM inventory WHERE batch_id=? AND batch_qty<=0", (batch_id,))
            if action_type == "Transfer":
                new_batch = f"TR{int(action_id):06d}"
                conn.execute(
                    """INSERT INTO inventory(batch_id,product_id,store_id,batch_qty,received_date,expiry_date)
                       VALUES(?,?,?,?,DATE('now'),?)""",
                    (new_batch,product_id,str(target_store).strip(),int(quantity),expiry_date)
                )
        conn.execute(
            "UPDATE surplus_actions SET status=? WHERE action_id=?",
            (new_status,int(action_id))
        )

def add_partner(partner_name, location, contact_person="", phone="", email="", accepted_categories="", capacity_units=0):
    if not str(partner_name).strip() or not str(location).strip():
        raise ValueError("Partner name and location are required.")
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO redistribution_partners(partner_name,contact_person,phone,email,location,
                 accepted_categories,capacity_units,active)
               VALUES(?,?,?,?,?,?,?,1)""",
            (partner_name.strip(),contact_person or "",phone or "",email or "",location.strip(),
             accepted_categories or "",int(capacity_units or 0))
        )
    return int(cur.lastrowid)

def update_partner_status(partner_id, active):
    with get_connection() as conn:
        conn.execute("UPDATE redistribution_partners SET active=? WHERE partner_id=?", (1 if active else 0,int(partner_id)))

def update_redistribution(transaction_id, status, scheduled_pickup=None, notes=None):
    allowed = {"Requested","Scheduled","Picked up","Delivered","Rejected"}
    if status not in allowed:
        raise ValueError("Invalid redistribution status.")
    with get_connection() as conn:
        row = conn.execute(
            """SELECT action_id,batch_id,quantity,status FROM redistribution_transactions
               WHERE transaction_id=?""", (int(transaction_id),)
        ).fetchone()
        if row is None:
            raise ValueError("Redistribution transaction not found.")
        action_id,batch_id,quantity,old_status = row
        if old_status == "Delivered" and status != "Delivered":
            raise ValueError("Delivered transactions cannot be reversed.")
        if old_status != "Delivered" and status == "Delivered":
            batch = conn.execute("SELECT batch_qty,expiry_date FROM inventory WHERE batch_id=?", (batch_id,)).fetchone()
            if batch is None or batch[0] < quantity:
                raise ValueError("Not enough eligible stock remains to mark this donation delivered.")
            if pd.to_datetime(batch[1]).date() < datetime.now().date():
                raise ValueError("Expired stock cannot be marked as delivered.")
            conn.execute("UPDATE inventory SET batch_qty=batch_qty-? WHERE batch_id=?", (quantity,batch_id))
            conn.execute("DELETE FROM inventory WHERE batch_id=? AND batch_qty<=0", (batch_id,))
            conn.execute("UPDATE surplus_actions SET status='Completed' WHERE action_id=?", (action_id,))
        delivered_at = datetime.now().isoformat(timespec="seconds") if status == "Delivered" else None
        if status == "Rejected":
            conn.execute("UPDATE surplus_actions SET status='Cancelled' WHERE action_id=?", (action_id,))
        if scheduled_pickup is not None:
            scheduled_text = scheduled_pickup.isoformat() if hasattr(scheduled_pickup,"isoformat") else str(scheduled_pickup)
            conn.execute(
                """UPDATE redistribution_transactions SET status=?,scheduled_pickup=?,
                     delivered_at=COALESCE(?,delivered_at),notes=COALESCE(?,notes) WHERE transaction_id=?""",
                (status,scheduled_text,delivered_at,notes,int(transaction_id))
            )
        else:
            conn.execute(
                """UPDATE redistribution_transactions SET status=?,
                     delivered_at=COALESCE(?,delivered_at),notes=COALESCE(?,notes) WHERE transaction_id=?""",
                (status,delivered_at,notes,int(transaction_id))
            )

def replace_table_from_csv(table, uploaded_file):
    if table not in TABLE_COLUMNS:
        raise ValueError("Unsupported table.")
    frame = pd.read_csv(uploaded_file)
    required = TABLE_COLUMNS[table]
    missing = [col for col in required if col not in frame.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    frame = frame[required].copy()
    if frame.empty:
        raise ValueError("The uploaded CSV is empty.")
    numeric_cols = {
        "products":["shelf_life_days","selling_price","cost_price","pack_size"],
        "inventory":["batch_qty"],
        "sales":["quantity","unit_price","promotion_flag"],
        "purchase_journey":[],
        "consumer_feedback":["rating"],
        "waste_events":["quantity","unit_cost","waste_cost"],
        "surplus_actions":["quantity","discount_pct"],
        "redistribution_partners":["capacity_units","active"],
        "redistribution_transactions":["quantity"]
    }[table]
    for col in numeric_cols:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
        if frame[col].isna().any():
            raise ValueError(f"{col} must contain valid numeric values.")
    if table == "products" and (frame["shelf_life_days"] <= 0).any():
        raise ValueError("shelf_life_days must be greater than zero.")
    if table == "consumer_feedback" and (~frame["rating"].between(1,5)).any():
        raise ValueError("rating must be between 1 and 5.")
    date_cols = {
        "inventory":["received_date","expiry_date"], "sales":["sale_date"],
        "purchase_journey":["journey_date"], "consumer_feedback":["feedback_date"],
        "waste_events":["event_date"], "surplus_actions":["created_at"],
        "redistribution_transactions":["requested_at","scheduled_pickup","delivered_at"]
    }.get(table,[])
    for col in date_cols:
        parsed = pd.to_datetime(frame[col], errors="coerce")
        if col in ["scheduled_pickup","delivered_at"] and frame[col].isna().all():
            continue
        if parsed.isna().any() and not frame[col].isna().any():
            raise ValueError(f"{col} must contain valid dates.")
        frame[col] = parsed.astype("string")
    with get_connection() as conn:
        conn.execute(f"DELETE FROM {table}")
        frame.to_sql(table,conn,if_exists="append",index=False)
    return len(frame)

def reset_demo_data():
    from .demo_data import build_demo_frames, build_operational_demo
    with get_connection() as conn:
        for table in reversed(list(TABLE_COLUMNS)):
            conn.execute(f"DELETE FROM {table}")
        for table, frame in {**build_demo_frames(), **build_operational_demo()}.items():
            frame.to_sql(table,conn,if_exists="append",index=False)
        _apply_seeded_completed_movements(conn)
