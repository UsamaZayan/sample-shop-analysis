-- What each product earns per month, using the supplier cost on the day of the order.
SELECT substr(o.day, 1, 7) AS month,
       i.product_id, p.name_en,
       SUM(i.quantity) AS units,
       SUM(i.quantity * p.price) AS sales,
       SUM(i.quantity * (p.price - (
         SELECT c.unit_cost FROM supplier_costs c
         WHERE c.product_id = i.product_id AND c.valid_from <= o.day
         ORDER BY c.valid_from DESC LIMIT 1
       ))) AS profit
FROM order_items i
JOIN orders o USING (order_id)
JOIN products p USING (product_id)
WHERE o.status = 'delivered'
GROUP BY month, i.product_id
ORDER BY month, i.product_id;
