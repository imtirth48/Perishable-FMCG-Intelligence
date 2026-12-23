-- 1. Category sales and units
SELECT p.category, SUM(s.quantity) AS units_sold,
       ROUND(SUM(s.quantity*s.unit_price),2) AS sales_value
FROM sales s JOIN products p ON p.product_id=s.product_id
GROUP BY p.category ORDER BY sales_value DESC;

-- 2. Inventory exposure by batch
SELECT p.product_name, i.store_id, i.batch_id, i.batch_qty,
       CAST(julianday(i.expiry_date)-julianday('now') AS INTEGER) AS days_remaining
FROM inventory i JOIN products p ON p.product_id=i.product_id
ORDER BY days_remaining;

-- 3. Actual waste by category and reason
SELECT p.category, w.reason, SUM(w.quantity) AS waste_units,
       ROUND(SUM(w.waste_cost),2) AS recorded_waste_cost
FROM waste_events w JOIN products p ON p.product_id=w.product_id
GROUP BY p.category,w.reason ORDER BY recorded_waste_cost DESC;

-- 4. Planned vs completed recovery actions
SELECT action_type,status,SUM(quantity) AS units
FROM surplus_actions GROUP BY action_type,status ORDER BY action_type,status;

-- 5. Donation delivery outcomes
SELECT rp.partner_name, rt.status, SUM(rt.quantity) AS units
FROM redistribution_transactions rt
JOIN redistribution_partners rp ON rp.partner_id=rt.partner_id
GROUP BY rp.partner_name,rt.status ORDER BY rp.partner_name,rt.status;

-- 6. Customer perception by aspect
SELECT p.category, f.aspect, f.sentiment, COUNT(*) AS responses,
       ROUND(AVG(f.rating),2) AS average_rating
FROM consumer_feedback f JOIN products p ON p.product_id=f.product_id
GROUP BY p.category,f.aspect,f.sentiment ORDER BY p.category,f.aspect;
