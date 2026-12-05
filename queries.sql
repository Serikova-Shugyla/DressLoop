-- DressLoop - SQL queries for business questions (SQLite)
-- Analysis period: events from 2025-12-01 to 2026-11-30

-- Q1. How much of the time are dresses actually rented? (utilization by category)
WITH avail AS (
    SELECT dress_id, category,
           julianday('2026-11-30') - julianday(MAX(purchase_date, '2025-12-01')) + 1 AS days_available
    FROM dresses
),
rented AS (
    SELECT dress_id, SUM(julianday(return_date) - julianday(pickup_date) + 1) AS days_rented
    FROM bookings
    WHERE status <> 'cancelled' AND event_date BETWEEN '2025-12-01' AND '2026-11-30'
    GROUP BY dress_id
)
SELECT a.category,
       COUNT(*) AS dresses,
       ROUND(100.0 * SUM(COALESCE(r.days_rented, 0)) / SUM(a.days_available), 1) AS utilization_pct
FROM avail a LEFT JOIN rented r ON r.dress_id = a.dress_id
GROUP BY a.category
ORDER BY utilization_pct DESC;

-- Q2. How often do double bookings and "not cleaned in time" happen? (by month)
SELECT substr(event_date, 1, 7) AS month,
       COUNT(*) AS bookings,
       SUM(issue = 'double_booking') AS double_bookings,
       SUM(issue = 'not_cleaned_in_time') AS not_cleaned,
       ROUND(100.0 * SUM(issue IS NOT NULL) / COUNT(*), 1) AS conflict_rate_pct
FROM bookings
WHERE event_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY month
ORDER BY month;

-- Q3. Which bookings overlap on the same dress? (finds every double booking)
SELECT a.dress_id, d.code, a.booking_id AS first_booking, b.booking_id AS second_booking,
       a.pickup_date || ' - ' || a.return_date AS first_period,
       b.pickup_date || ' - ' || b.return_date AS second_period
FROM bookings a
JOIN bookings b ON b.dress_id = a.dress_id AND b.booking_id > a.booking_id
JOIN dresses d ON d.dress_id = a.dress_id
WHERE a.status <> 'cancelled' AND b.issue = 'double_booking'
  AND a.pickup_date <= b.return_date AND b.pickup_date <= a.return_date
ORDER BY a.pickup_date;

-- Q4. Which category and size do clients ask for but we cannot give? (what to buy)
SELECT category, size, COUNT(*) AS lost_requests
FROM lost_requests
WHERE event_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY category, size
ORDER BY lost_requests DESC
LIMIT 10;

-- Q5. Revenue by channel
SELECT channel,
       COUNT(*) AS bookings,
       SUM(amount_paid) AS revenue_kzt,
       ROUND(100.0 * SUM(amount_paid) / (SELECT SUM(amount_paid) FROM bookings
                                         WHERE event_date BETWEEN '2025-12-01' AND '2026-11-30'), 1) AS share_pct
FROM bookings
WHERE event_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY channel
ORDER BY revenue_kzt DESC;

-- Q6. Which dresses paid back their purchase price? (ROI per dress, top and bottom)
SELECT d.code, d.name, d.category, d.size, d.purchase_price,
       COALESCE(SUM(b.amount_paid), 0) AS revenue_kzt,
       ROUND(100.0 * COALESCE(SUM(b.amount_paid), 0) / d.purchase_price, 0) AS payback_pct
FROM dresses d
LEFT JOIN bookings b ON b.dress_id = d.dress_id AND b.event_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY d.dress_id
ORDER BY payback_pct DESC;

-- Q7. How fast is dry cleaning and how often is it late? (standard deadline 3 days)
SELECT COUNT(*) AS jobs,
       ROUND(AVG(julianday(done_at) - julianday(sent_at)), 2) AS avg_days,
       ROUND(100.0 * SUM(done_at <= due_at) / COUNT(*), 1) AS on_time_pct
FROM cleaning_jobs
WHERE status = 'done' AND sent_at BETWEEN '2025-12-01' AND '2026-11-30';

-- Q8. What share of clients rented more than once? (repeat-customer rate)
SELECT COUNT(*) AS clients,
       SUM(n >= 2) AS repeat_clients,
       ROUND(100.0 * SUM(n >= 2) / COUNT(*), 1) AS repeat_rate_pct
FROM (SELECT customer_id, COUNT(*) AS n FROM bookings
      WHERE status <> 'cancelled' AND event_date BETWEEN '2025-12-01' AND '2026-11-30'
      GROUP BY customer_id);

-- Q9. How much do conflicts cost the business? (discounts, refunds, express cleaning at 8 000 KZT)
SELECT SUM(CASE WHEN resolution = 'substitute_discount' THEN rental_price - amount_paid ELSE 0 END) AS discounts_kzt,
       SUM(CASE WHEN resolution = 'refund' THEN rental_price ELSE 0 END) AS refunds_kzt,
       SUM(CASE WHEN resolution = 'express_cleaning' THEN 8000 ELSE 0 END) AS express_cleaning_kzt,
       SUM(CASE WHEN resolution = 'substitute_discount' THEN rental_price - amount_paid
                WHEN resolution = 'refund' THEN rental_price
                WHEN resolution = 'express_cleaning' THEN 8000 ELSE 0 END) AS total_cost_kzt
FROM bookings
WHERE event_date BETWEEN '2025-12-01' AND '2026-11-30';

-- Q10. Which future reservations break the TO-BE rule "3 days for cleaning after the dress is back"?
--      (uses the view rental_periods, so courier days of regional rentals are counted)
SELECT d.code, prev.back_date AS previous_back, nxt.out_date AS next_out,
       COALESCE(nxt.city, prev.city, '-') AS region,
       CAST(julianday(nxt.out_date) - julianday(prev.back_date) AS INTEGER) AS gap_days
FROM rental_periods nxt
JOIN rental_periods prev ON prev.dress_id = nxt.dress_id
                        AND prev.booking_id <> nxt.booking_id
                        AND prev.status <> 'cancelled'
                        AND prev.back_date < nxt.out_date
JOIN dresses d ON d.dress_id = nxt.dress_id
WHERE nxt.status = 'reserved'
  AND julianday(nxt.out_date) - julianday(prev.back_date) <= 3
  AND prev.back_date = (SELECT MAX(p2.back_date) FROM rental_periods p2
                        WHERE p2.dress_id = nxt.dress_id AND p2.status <> 'cancelled'
                          AND p2.back_date < nxt.out_date)
ORDER BY nxt.out_date;

-- Q11. Regional clients: how often is the dress delivered and returned on time? (by city)
SELECT z.city, z.distance_km,
       COUNT(DISTINCT s.booking_id) AS rentals,
       ROUND(100.0 * SUM(s.direction = 'outbound' AND s.arrived_at <= s.due_at)
             / SUM(s.direction = 'outbound'), 1) AS delivered_on_time_pct,
       ROUND(100.0 * SUM(s.direction = 'return' AND s.arrived_at <= s.due_at)
             / SUM(s.direction = 'return'), 1) AS returned_on_time_pct,
       ROUND(AVG(CASE WHEN s.direction = 'return' AND s.arrived_at > s.due_at
                      THEN julianday(s.arrived_at) - julianday(s.due_at) END), 1) AS avg_days_late
FROM shipments s
JOIN delivery_zones z ON z.zone_id = s.zone_id
JOIN bookings b ON b.booking_id = s.booking_id
WHERE s.status = 'arrived' AND b.event_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY z.city
ORDER BY rentals DESC;

-- Q12. What do late regional returns cost? (conflicts they caused + taxis the owner paid to collect dresses)
WITH late AS (
    SELECT s.booking_id, b.dress_id, b.return_date, s.shop_cost
    FROM shipments s JOIN bookings b ON b.booking_id = s.booking_id
    WHERE s.direction = 'return' AND s.status = 'arrived' AND s.arrived_at > s.due_at
      AND b.event_date BETWEEN '2025-12-01' AND '2026-11-30'
),
caused AS (   -- next rental of the same dress that was hit by "not cleaned in time"
    SELECT n.booking_id, n.resolution, n.rental_price, n.amount_paid
    FROM late l
    JOIN bookings n ON n.dress_id = l.dress_id AND n.issue = 'not_cleaned_in_time'
     AND n.pickup_date = (SELECT MIN(x.pickup_date) FROM bookings x
                          WHERE x.dress_id = l.dress_id AND x.status <> 'cancelled' AND x.pickup_date > l.return_date)
)
SELECT (SELECT COUNT(*) FROM late) AS late_returns,
       (SELECT COUNT(*) FROM caused) AS conflicts_caused,
       (SELECT SUM(CASE WHEN resolution = 'substitute_discount' THEN rental_price - amount_paid
                        WHEN resolution = 'express_cleaning' THEN 8000 ELSE 0 END) FROM caused) AS conflict_cost_kzt,
       (SELECT SUM(shop_cost) FROM late) AS emergency_taxi_kzt,
       (SELECT COUNT(*) FROM late WHERE shop_cost > 0) AS emergency_trips;
