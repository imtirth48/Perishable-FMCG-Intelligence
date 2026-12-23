"""Retailer-focused surplus and waste indicators (heuristic, not an ML forecast)."""
from __future__ import annotations
import pandas as pd
from .analytics import inventory_enriched

def build_surplus_opportunities(products, inventory, sales, lookback_days=14):
    """
    Estimate potential surplus by batch using recent average daily sales and FEFO order.
    Sales are allocated to earliest-expiry batches first. This is a simple rule-based
    planning heuristic; it is not a demand forecast or confirmed waste quantity.
    """
    if inventory.empty or products.empty:
        return pd.DataFrame()
    inv = inventory_enriched(inventory, products)
    inv = inv[(inv["batch_qty"] > 0) & (inv["days_remaining"] >= 0)].copy()
    if inv.empty:
        return pd.DataFrame()

    s = sales.copy()
    if not s.empty:
        s["sale_date"] = pd.to_datetime(s["sale_date"], errors="coerce")
        today = pd.Timestamp.today().normalize()
        recent = s[s["sale_date"] >= today - pd.Timedelta(days=lookback_days)]
        demand = recent.groupby(["product_id","store_id"])["quantity"].sum().to_dict()
    else:
        demand = {}

    rows = []
    for (product_id, store_id), group in inv.groupby(["product_id","store_id"]):
        g = group.sort_values(["expiry_date","received_date","batch_id"]).copy()
        total_units = int(g["batch_qty"].sum())
        units_sold = float(demand.get((product_id,store_id),0))
        avg_daily = units_sold / float(lookback_days)
        previous_batch_units = 0
        for _, batch in g.iterrows():
            days_left = int(batch["days_remaining"])
            days_window = max(days_left + 1, 1)
            projected_demand = avg_daily * days_window
            demand_left_for_batch = max(projected_demand - previous_batch_units, 0)
            estimated_surplus = max(int(batch["batch_qty"]) - demand_left_for_batch, 0)
            estimated_surplus = min(estimated_surplus, int(batch["batch_qty"]))
            # Only show batches expiring within 5 days, or batches with a meaningful surplus estimate.
            if days_left <= 5 or estimated_surplus > 0:
                unit_cost_value = products.loc[products["product_id"]==product_id,"cost_price"].iloc[0]
                unit_cost = float(unit_cost_value) if pd.notna(unit_cost_value) else 0.0
                rows.append({
                    "batch_id":batch["batch_id"],
                    "product_id":product_id,
                    "product_name":batch["product_name"],
                    "category":batch["category"],
                    "store_id":store_id,
                    "batch_qty":int(batch["batch_qty"]),
                    "days_remaining":days_left,
                    "expiry_date":batch["expiry_date"],
                    "avg_daily_demand":round(avg_daily,2),
                    "projected_demand_before_expiry":round(projected_demand,1),
                    "estimated_surplus_units":int(estimated_surplus),
                    "estimated_surplus_cost":round(estimated_surplus*unit_cost,2),
                })
            previous_batch_units += int(batch["batch_qty"])

    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.sort_values(["days_remaining","estimated_surplus_units"],ascending=[True,False])
    return result

def build_impact_summary(waste_events, actions, transactions):
    waste_cost = float(waste_events["waste_cost"].sum()) if not waste_events.empty else 0.0
    waste_units = int(waste_events["quantity"].sum()) if not waste_events.empty else 0
    completed = actions[actions["status"]=="Completed"] if not actions.empty else actions
    markdown_units = int(completed.loc[completed["action_type"]=="Markdown","quantity"].sum()) if not completed.empty else 0
    transfer_units = int(completed.loc[completed["action_type"]=="Transfer","quantity"].sum()) if not completed.empty else 0
    donated_units = int(transactions.loc[transactions["status"]=="Delivered","quantity"].sum()) if not transactions.empty else 0
    planned_units = int(actions.loc[actions["status"]=="Planned","quantity"].sum()) if not actions.empty else 0
    return {
        "waste_units":waste_units,
        "waste_cost":waste_cost,
        "markdown_units":markdown_units,
        "transfer_units":transfer_units,
        "donated_units":donated_units,
        "planned_units":planned_units,
    }
