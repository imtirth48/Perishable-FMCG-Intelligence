"""Reusable analytics for category, inventory, journey and health calculations."""
import pandas as pd
from .database import load_table

def prepare_frames():
    frames = {name: load_table(name) for name in [
        "products","inventory","sales","purchase_journey","consumer_feedback"
    ]}
    for col in ["received_date","expiry_date"]:
        frames["inventory"][col] = pd.to_datetime(frames["inventory"][col], errors="coerce")
    for table, col in [
        ("sales","sale_date"),
        ("purchase_journey","journey_date"),
        ("consumer_feedback","feedback_date")
    ]:
        frames[table][col] = pd.to_datetime(frames[table][col], errors="coerce")
    return frames

def inventory_enriched(inventory, products):
    """Add product labels and lifecycle fields. Safe to call on raw OR already-enriched inventory."""
    if inventory.empty:
        return inventory.copy()

    result = inventory.copy()
    # Avoid the _x/_y columns and KeyError caused by enriching the same frame twice.
    if "shelf_life_days" not in result.columns:
        product_fields = products[["product_id","product_name","category","shelf_life_days"]].drop_duplicates("product_id")
        result = result.merge(product_fields, on="product_id", how="left", validate="many_to_one")
    else:
        # If labels are absent, add only those labels without duplicating shelf_life_days.
        fields = [c for c in ["product_name","category"] if c not in result.columns]
        if fields:
            labels = products[["product_id"] + fields].drop_duplicates("product_id")
            result = result.merge(labels, on="product_id", how="left", validate="many_to_one")

    today = pd.Timestamp.today().normalize()
    result["received_date"] = pd.to_datetime(result["received_date"], errors="coerce")
    result["expiry_date"] = pd.to_datetime(result["expiry_date"], errors="coerce")
    result["days_remaining"] = (result["expiry_date"].dt.normalize() - today).dt.days
    shelf_life = pd.to_numeric(result["shelf_life_days"], errors="coerce").replace(0, pd.NA)
    result["lifecycle_pct_remaining"] = (
        result["days_remaining"].clip(lower=0) / shelf_life * 100
    ).fillna(0).clip(0,100)
    result["expiry_status"] = result["days_remaining"].apply(
        lambda d: "Expired" if pd.notna(d) and d < 0
        else ("Critical · 0–2 days" if pd.notna(d) and d <= 2
        else ("Watch · 3–5 days" if pd.notna(d) and d <= 5 else "Fresh · 6+ days"))
    )
    return result

def category_metrics(products, sales, inventory):
    product_frame = products.copy()
    if not sales.empty:
        s = sales.copy()
        s["revenue"] = pd.to_numeric(s["quantity"], errors="coerce").fillna(0) * pd.to_numeric(s["unit_price"], errors="coerce").fillna(0)
        sales_agg = s.groupby("product_id", as_index=False).agg(
            units_sold=("quantity","sum"), revenue=("revenue","sum")
        )
        product_frame = product_frame.merge(sales_agg, on="product_id", how="left")
    else:
        product_frame["units_sold"], product_frame["revenue"] = 0, 0
    product_frame[["units_sold","revenue"]] = product_frame[["units_sold","revenue"]].fillna(0)

    if not inventory.empty:
        stock = inventory.groupby("product_id", as_index=False).agg(stock_units=("batch_qty","sum"))
        product_frame = product_frame.merge(stock, on="product_id", how="left")
    else:
        product_frame["stock_units"] = 0
    product_frame["stock_units"] = product_frame["stock_units"].fillna(0)

    return product_frame.groupby("category", as_index=False).agg(
        units_sold=("units_sold","sum"),
        revenue=("revenue","sum"),
        stock_units=("stock_units","sum")
    ).sort_values("revenue", ascending=False)

def product_health(products, sales, inventory, feedback):
    """
    Illustrative portfolio index:
      freshness 40%, 7-day demand momentum 35%, consumer rating 25%.
    Pass RAW inventory to this function. It also tolerates enriched input.
    """
    out = products[["product_id","product_name","category","shelf_life_days"]].copy()

    enriched = inventory_enriched(inventory, products)
    if enriched.empty:
        fresh = pd.DataFrame(columns=["product_id","freshness_score","stock_units","expiry_risk_units"])
    else:
        enriched["weighted_freshness"] = enriched["lifecycle_pct_remaining"] * enriched["batch_qty"]
        enriched["risk_units"] = enriched["batch_qty"].where(enriched["days_remaining"] <= 2, 0)
        fresh = enriched.groupby("product_id").agg(
            weighted_freshness=("weighted_freshness","sum"),
            stock_units=("batch_qty","sum"),
            expiry_risk_units=("risk_units","sum")
        ).reset_index()
        fresh["freshness_score"] = (
            fresh["weighted_freshness"] / fresh["stock_units"].replace(0, pd.NA)
        ).fillna(50).clip(0,100)
        fresh = fresh.drop(columns=["weighted_freshness"])

    out = out.merge(fresh, on="product_id", how="left")
    for col, default in [("freshness_score",50),("stock_units",0),("expiry_risk_units",0)]:
        out[col] = out[col].fillna(default)

    if sales.empty:
        demand = pd.DataFrame(columns=["product_id","demand_score","units_30d"])
    else:
        s = sales.copy()
        s["sale_date"] = pd.to_datetime(s["sale_date"], errors="coerce")
        today = pd.Timestamp.today().normalize()
        recent = s[s["sale_date"] >= today - pd.Timedelta(days=30)]
        demand = recent.groupby("product_id")["quantity"].sum().rename("units_30d").reset_index()
        last7 = s[s["sale_date"] >= today - pd.Timedelta(days=7)].groupby("product_id")["quantity"].sum()
        previous7 = s[
            (s["sale_date"] >= today - pd.Timedelta(days=14)) &
            (s["sale_date"] < today - pd.Timedelta(days=7))
        ].groupby("product_id")["quantity"].sum()
        scores = []
        for product_id in out["product_id"]:
            current = float(last7.get(product_id,0))
            previous = float(previous7.get(product_id,0))
            if current == 0 and previous == 0:
                score = 50.0
            elif previous == 0:
                score = 75.0
            else:
                score = max(0.0, min(100.0, 50.0 + ((current-previous)/previous)*50.0))
            scores.append((product_id, score))
        demand = demand.merge(
            pd.DataFrame(scores, columns=["product_id","demand_score"]),
            on="product_id", how="outer"
        )

    out = out.merge(demand, on="product_id", how="left")
    out[["demand_score","units_30d"]] = out[["demand_score","units_30d"]].fillna(
        {"demand_score":50,"units_30d":0}
    )

    if feedback.empty:
        sentiment = pd.DataFrame(columns=["product_id","avg_rating","sentiment_score"])
    else:
        sentiment = feedback.groupby("product_id").agg(avg_rating=("rating","mean")).reset_index()
        sentiment["sentiment_score"] = (sentiment["avg_rating"] / 5 * 100).clip(0,100)
    out = out.merge(sentiment, on="product_id", how="left")
    out[["avg_rating","sentiment_score"]] = out[["avg_rating","sentiment_score"]].fillna(
        {"avg_rating":3,"sentiment_score":60}
    )

    out["health_score"] = (
        out["freshness_score"] * .40 +
        out["demand_score"] * .35 +
        out["sentiment_score"] * .25
    ).round(1)
    out["health_status"] = out["health_score"].apply(
        lambda value: "Healthy" if value >= 75 else ("Watch" if value >= 55 else "At risk")
    )
    return out.sort_values("health_score")

def filter_by_category(frame, selected):
    if selected == "All categories" or "category" not in frame.columns:
        return frame.copy()
    return frame[frame["category"] == selected].copy()
