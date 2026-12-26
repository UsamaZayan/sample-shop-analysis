-- WELCOME10 is for a first order. How much of it goes to people who had ordered before?
WITH ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer ORDER BY placed_at) AS nth
  FROM orders
)
SELECT CASE WHEN nth = 1 THEN 'First order' ELSE 'Later order' END AS who,
       COUNT(*) AS orders,
       SUM(discount_code = 'WELCOME10') AS with_code,
       ROUND(SUM(discount), 2) AS discount_given
FROM ranked
WHERE status = 'delivered'
GROUP BY who;
