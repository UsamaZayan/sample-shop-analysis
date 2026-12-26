SELECT substr(day, 1, 7) AS month, COUNT(*) AS orders, ROUND(SUM(total), 2) AS sales
FROM orders
WHERE status = 'delivered'
GROUP BY month
ORDER BY month;
