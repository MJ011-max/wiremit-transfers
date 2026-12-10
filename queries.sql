-- Task 1 queries (PostgreSQL). Run with:  psql "$DATABASE_URL" -f queries.sql

-- (a) PENDING transfers older than 1 hour, with customer and recipient names.
--     Oldest first, so the ones that have been stuck longest are at the top.
SELECT t.id,
       c.full_name AS customer_name,
       r.full_name AS recipient_name,
       t.amount,
       t.fee,
       t.total,
       t.created_at
FROM transfers t
JOIN customers  c ON c.id = t.customer_id
JOIN recipients r ON r.id = t.recipient_id
WHERE t.status = 'PENDING'
  AND t.created_at < now() - interval '1 hour'
ORDER BY t.created_at;

-- (b) Total amount and total fees per customer for this month, highest first.
--     Assumption: FAILED and CANCELLED transfers are left out, because no money
--     moves and no fee is earned on them. To count every transfer, delete the
--     status condition. "This month" uses the database session's time zone.
SELECT c.id,
       c.full_name,
       COUNT(*)      AS transfers,
       SUM(t.amount) AS total_amount,
       SUM(t.fee)    AS total_fees
FROM transfers t
JOIN customers c ON c.id = t.customer_id
WHERE t.created_at >= date_trunc('month', now())
  AND t.created_at <  date_trunc('month', now()) + interval '1 month'
  AND t.status IN ('PENDING', 'PAID')
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC, c.full_name;

-- (c) Customers who have never sent a transfer.
SELECT c.id, c.full_name, c.email
FROM customers c
WHERE NOT EXISTS (
    SELECT 1 FROM transfers t WHERE t.customer_id = c.id
)
ORDER BY c.id;
