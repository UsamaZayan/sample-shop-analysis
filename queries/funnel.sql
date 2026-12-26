-- Visits, carts, checkouts and orders for each week, language and device.
WITH placed AS (
  SELECT day, language, device,
         COUNT(*) AS orders,
         SUM(status = 'delivered') AS delivered,
         SUM(CASE WHEN status = 'delivered' THEN total ELSE 0 END) AS sales
  FROM orders
  GROUP BY day, language, device
)
SELECT date(v.date, 'weekday 0', '-6 days') AS week,  -- the Monday that starts the week
       v.date AS day, v.language, v.device, v.visits, v.carts, v.checkouts,
       COALESCE(p.orders, 0) AS orders,
       COALESCE(p.delivered, 0) AS delivered,
       COALESCE(p.sales, 0) AS sales
FROM visits v
LEFT JOIN placed p ON p.day = v.date AND p.language = v.language AND p.device = v.device
ORDER BY v.date, v.language, v.device;
