-- Each customer's first delivered order, and whether they ordered again within 90 days.
-- Only customers whose first order is old enough to have had those 90 days.
WITH ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer ORDER BY placed_at) AS nth
  FROM orders
)
SELECT f.customer, f.city, f.language, f.device, f.delivery_days, f.total,
       EXISTS (
         SELECT 1 FROM orders later
         WHERE later.customer = f.customer
           AND later.placed_at > f.placed_at
           AND julianday(later.day) - julianday(f.day) <= 90
       ) AS came_back
FROM ranked f
WHERE f.nth = 1
  AND f.status = 'delivered'
  AND julianday((SELECT MAX(day) FROM orders)) - julianday(f.day) >= 90;
