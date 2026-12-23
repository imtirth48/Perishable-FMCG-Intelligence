"""Synthetic demo data only. Never represents actual retailer or consumer records."""
import random
from datetime import date, timedelta
import pandas as pd

PRODUCTS = [
    ("P001","Full Cream Milk 1L","Dairy","DailyPure",5,64,48,12,"pack"),
    ("P002","Curd 500g","Dairy","DailyPure",7,42,29,12,"cup"),
    ("P003","Paneer 200g","Dairy","FarmFresh",7,92,67,8,"pack"),
    ("P004","Greek Yogurt 400g","Dairy","Cultured",10,115,82,8,"tub"),
    ("P005","White Bread 400g","Bakery","BakeHouse",4,38,24,18,"loaf"),
    ("P006","Burger Buns 6-pack","Bakery","BakeHouse",5,45,28,12,"pack"),
    ("P007","Fresh Cream Cake Slice","Bakery","SweetCrumb",3,75,44,8,"piece"),
    ("P008","Fresh Orange Juice 1L","Beverages","Pressed",6,125,86,8,"bottle"),
    ("P009","Coconut Water 200ml","Beverages","Pressed",10,45,26,18,"bottle"),
    ("P010","Fresh Veg Sandwich","Ready-to-eat","QuickBite",2,85,53,10,"pack"),
    ("P011","Garden Salad Bowl","Ready-to-eat","GreenFork",3,110,69,8,"bowl"),
    ("P012","Cut Fruit Cup","Fresh Produce","GreenFork",2,65,37,12,"cup"),
]

COMMENTS = {
 "Freshness": {
  "Positive":["Very fresh when opened.","Fresh taste and good texture.","Freshness was better than expected."],
  "Neutral":["Freshness was acceptable.","It was okay for the price.","No strong opinion about freshness."],
  "Negative":["Did not feel fresh on purchase day.","Product seemed close to expiry.","Texture was not fresh."]},
 "Taste": {
  "Positive":["Taste was excellent.","Good flavour; would buy again.","Consistent taste and quality."],
  "Neutral":["Taste was average.","It was fine, nothing special.","Taste was acceptable."],
  "Negative":["Taste was disappointing.","Flavour was different from last time.","Would not buy again because of taste."]},
 "Price": {
  "Positive":["Good value for money.","Price feels fair for the quality.","Worth the price."],
  "Neutral":["Price is reasonable.","Price is neither high nor low.","Could be a little cheaper."],
  "Negative":["Too expensive for such a short shelf life.","Price feels too high.","Not good value at this price."]},
 "Packaging": {
  "Positive":["Packaging was secure.","Pack was clean and easy to use.","Packaging kept the product intact."],
  "Neutral":["Packaging was standard.","No issue with the pack.","Packaging was acceptable."],
  "Negative":["Pack was leaking or damaged.","Packaging was difficult to open.","Seal quality needs improvement."]},
 "Availability": {
  "Positive":["Found it easily in store.","Product was available when needed.","Good availability."],
  "Neutral":["Availability was normal.","Usually available.","Availability was acceptable."],
  "Negative":["Product was out of stock.","Could not find it on the shelf.","Availability is inconsistent."]}
}

def build_demo_frames():
    rng = random.Random(20261223)
    today = date.today()
    products = pd.DataFrame(PRODUCTS, columns=[
        "product_id","product_name","category","brand","shelf_life_days",
        "selling_price","cost_price","pack_size","unit"
    ])
    stores = ["Vadodara Central","Ahmedabad West","Pune North"]

    inventory_rows, batch_no = [], 1
    for p in PRODUCTS:
        pid, _, _, _, shelf, *_ = p
        for store in stores:
            # A range of stock ages deliberately creates all lifecycle states.
            for remaining in [rng.randint(-2, shelf), rng.randint(1, shelf)]:
                received = today - timedelta(days=max(0, shelf - remaining))
                inventory_rows.append({
                    "batch_id": f"B{batch_no:04d}", "product_id": pid, "store_id": store,
                    "batch_qty": rng.randint(5, 38), "received_date": received.isoformat(),
                    "expiry_date": (today + timedelta(days=remaining)).isoformat()
                })
                batch_no += 1
    inventory = pd.DataFrame(inventory_rows)

    base_demand = {"P001":22,"P002":15,"P003":9,"P004":7,"P005":19,"P006":8,
                   "P007":5,"P008":7,"P009":13,"P010":8,"P011":6,"P012":10}
    sales_rows, sale_id = [], 1
    for offset in range(90, 0, -1):
        d = today - timedelta(days=offset)
        for p in PRODUCTS:
            pid = p[0]
            weekend = 1.22 if d.weekday() >= 5 else 1.0
            trend = 1.0 + (90 - offset) * .001
            qty = max(0, round(rng.gauss(base_demand[pid] * weekend * trend, max(1, base_demand[pid] * .22))))
            promo = int(rng.random() < .13)
            sales_rows.append({
                "sale_id": sale_id, "sale_date": d.isoformat(), "store_id": rng.choice(stores),
                "product_id": pid, "quantity": qty,
                "unit_price": round(p[5] * (.9 if promo else 1), 2), "promotion_flag": promo
            })
            sale_id += 1
    sales = pd.DataFrame(sales_rows)

    reason_names = ["Out of stock","Price","Freshness concern","Promotion","Brand preference"]
    reason_weights = [.32,.22,.18,.16,.12]
    journey_rows, journey_id = [], 1
    for _ in range(520):
        intended = rng.choice(PRODUCTS)
        same_category = [p for p in PRODUCTS if p[2] == intended[2] and p[0] != intended[0]]
        other_category = [p for p in PRODUCTS if p[2] != intended[2]]
        if rng.random() < .67:
            purchased = intended
        else:
            purchased = rng.choice(same_category if same_category and rng.random() < .75 else other_category)
        reason = "Bought intended product" if purchased[0] == intended[0] else rng.choices(reason_names, weights=reason_weights)[0]
        journey_rows.append({
            "journey_id": journey_id, "journey_date": (today - timedelta(days=rng.randint(0,59))).isoformat(),
            "intended_product_id": intended[0], "purchased_product_id": purchased[0],
            "switch_reason": reason, "store_id": rng.choice(stores)
        })
        journey_id += 1
    journeys = pd.DataFrame(journey_rows)

    sentiments = ["Positive","Neutral","Negative"]
    feedback_rows, feedback_id = [], 1
    for _ in range(360):
        p = rng.choice(PRODUCTS)
        aspect = rng.choice(list(COMMENTS))
        sentiment = rng.choices(sentiments, weights=[.48,.22,.30])[0]
        rating = rng.randint(4,5) if sentiment == "Positive" else (3 if sentiment == "Neutral" else rng.randint(1,2))
        feedback_rows.append({
            "feedback_id": feedback_id, "feedback_date": (today - timedelta(days=rng.randint(0,59))).isoformat(),
            "product_id": p[0], "rating": rating, "comment": rng.choice(COMMENTS[aspect][sentiment]),
            "sentiment": sentiment, "aspect": aspect
        })
        feedback_id += 1
    feedback = pd.DataFrame(feedback_rows)

    return {
        "products": products, "inventory": inventory, "sales": sales,
        "purchase_journey": journeys, "consumer_feedback": feedback
    }


def build_operational_demo():
    """Seed clearly synthetic operational examples for waste, surplus and redistribution."""
    import pandas as pd
    from datetime import datetime

    today = date.today()
    partners = pd.DataFrame([
        {"partner_id":1,"partner_name":"Community Food Collective","contact_person":"Demo Contact A","phone":"0000000001","email":"demo-a@example.org","location":"Vadodara","accepted_categories":"Bakery,Dairy,Fresh Produce","capacity_units":120,"active":1},
        {"partner_id":2,"partner_name":"City Meal Support Network","contact_person":"Demo Contact B","phone":"0000000002","email":"demo-b@example.org","location":"Ahmedabad","accepted_categories":"Dairy,Ready-to-eat,Beverages","capacity_units":90,"active":1},
        {"partner_id":3,"partner_name":"Neighbourhood Food Bank","contact_person":"Demo Contact C","phone":"0000000003","email":"demo-c@example.org","location":"Pune","accepted_categories":"Bakery,Fresh Produce","capacity_units":70,"active":1},
    ])
    waste = pd.DataFrame([
        {"waste_id":1,"event_date":(today-timedelta(days=8)).isoformat(),"batch_id":"B0025","product_id":"P005","store_id":"Vadodara Central","quantity":3,"reason":"Expired","unit_cost":24.0,"waste_cost":72.0,"notes":"Synthetic example of expired bread."},
        {"waste_id":2,"event_date":(today-timedelta(days=6)).isoformat(),"batch_id":"B0055","product_id":"P010","store_id":"Ahmedabad West","quantity":2,"reason":"Damaged packaging","unit_cost":53.0,"waste_cost":106.0,"notes":"Synthetic example."},
        {"waste_id":3,"event_date":(today-timedelta(days=4)).isoformat(),"batch_id":"B0015","product_id":"P003","store_id":"Pune North","quantity":1,"reason":"Quality rejection","unit_cost":67.0,"waste_cost":67.0,"notes":"Synthetic example."},
    ])
    actions = pd.DataFrame([
        {"action_id":1,"created_at":(today-timedelta(days=2)).isoformat()+"T09:00:00","batch_id":"B0002","product_id":"P001","store_id":"Vadodara Central","action_type":"Markdown","quantity":4,"discount_pct":15.0,"target_store":"","partner_id":None,"status":"Completed","notes":"Synthetic demo markdown completed."},
        {"action_id":2,"created_at":(today-timedelta(days=1)).isoformat()+"T10:30:00","batch_id":"B0026","product_id":"P005","store_id":"Ahmedabad West","action_type":"Transfer","quantity":5,"discount_pct":0.0,"target_store":"Vadodara Central","partner_id":None,"status":"Planned","notes":"Synthetic transfer proposal."},
        {"action_id":3,"created_at":(today-timedelta(days=1)).isoformat()+"T11:00:00","batch_id":"B0038","product_id":"P007","store_id":"Pune North","action_type":"Donation","quantity":3,"discount_pct":0.0,"target_store":"","partner_id":1,"status":"Planned","notes":"Synthetic donation proposal."},
        {"action_id":4,"created_at":(today-timedelta(days=5)).isoformat()+"T09:00:00","batch_id":"B0039","product_id":"P007","store_id":"Pune North","action_type":"Donation","quantity":2,"discount_pct":0.0,"target_store":"","partner_id":3,"status":"Completed","notes":"Synthetic delivered donation example."},
    ])
    transactions = pd.DataFrame([
        {"transaction_id":1,"action_id":3,"partner_id":1,"batch_id":"B0038","product_id":"P007","store_id":"Pune North","quantity":3,"requested_at":(today-timedelta(days=1)).isoformat()+"T11:05:00","scheduled_pickup":(today+timedelta(days=1)).isoformat(),"status":"Scheduled","delivered_at":None,"notes":"Synthetic scheduled pickup."},
        {"transaction_id":2,"action_id":4,"partner_id":3,"batch_id":"B0039","product_id":"P007","store_id":"Pune North","quantity":2,"requested_at":(today-timedelta(days=5)).isoformat()+"T09:10:00","scheduled_pickup":(today-timedelta(days=4)).isoformat(),"status":"Delivered","delivered_at":(today-timedelta(days=4)).isoformat()+"T12:00:00","notes":"Synthetic delivered donation example."}
    ])
    return {
        "waste_events":waste,
        "surplus_actions":actions,
        "redistribution_partners":partners,
        "redistribution_transactions":transactions
    }
