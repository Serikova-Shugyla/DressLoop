-- DressLoop - information system for an evening dress rental (SQLite)
-- 9 tables (7 core + delivery_zones and shipments for regional clients)

DROP VIEW IF EXISTS rental_periods;
DROP TABLE IF EXISTS shipments;
DROP TABLE IF EXISTS delivery_zones;
DROP TABLE IF EXISTS damage_reports;
DROP TABLE IF EXISTS cleaning_jobs;
DROP TABLE IF EXISTS bookings;
DROP TABLE IF EXISTS lost_requests;
DROP TABLE IF EXISTS dresses;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS staff;

-- Employees who take bookings
CREATE TABLE staff (
    staff_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL           -- owner, manager
);

-- Clients
CREATE TABLE customers (
    customer_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    phone         TEXT NOT NULL UNIQUE,
    source        TEXT,                   -- Instagram, WhatsApp, Walk-in, Referral
    created_at    TEXT NOT NULL           -- YYYY-MM-DD
);

-- Rental stock: every physical dress
CREATE TABLE dresses (
    dress_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    code           TEXT NOT NULL UNIQUE,  -- D001
    name           TEXT NOT NULL,
    category       TEXT NOT NULL,         -- Evening, Uzatu, Prom, National
    size           TEXT NOT NULL,         -- XS, S, M, L, XL
    color          TEXT NOT NULL,
    purchase_price INTEGER NOT NULL,      -- KZT
    rental_price   INTEGER NOT NULL,      -- KZT per rental (3 days)
    deposit        INTEGER NOT NULL,      -- KZT, returned after check
    purchase_date  TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'active'  -- active, retired
);

-- Rentals: one row = one dress for one client for one event
CREATE TABLE bookings (
    booking_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    dress_id      INTEGER NOT NULL REFERENCES dresses(dress_id),
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id),
    staff_id      INTEGER NOT NULL REFERENCES staff(staff_id),
    created_at    TEXT NOT NULL,
    event_type    TEXT NOT NULL,          -- Toi, Uzatu, Prom, Corporate, Other
    event_date    TEXT NOT NULL,
    pickup_date   TEXT NOT NULL,          -- usually event_date - 1
    return_date   TEXT NOT NULL,          -- usually event_date + 1
    channel       TEXT NOT NULL,          -- Instagram, WhatsApp, Walk-in, Referral
    status        TEXT NOT NULL,          -- reserved, picked_up, returned, cancelled
    rental_price  INTEGER NOT NULL,
    prepayment    INTEGER NOT NULL DEFAULT 0,
    amount_paid   INTEGER NOT NULL DEFAULT 0,  -- final rental revenue
    issue         TEXT,                   -- NULL, double_booking, not_cleaned_in_time
    resolution    TEXT                    -- NULL, substitute_discount, express_cleaning, refund
);

-- Dry cleaning after each return (outsourced partner)
CREATE TABLE cleaning_jobs (
    job_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id    INTEGER NOT NULL REFERENCES bookings(booking_id),
    dress_id      INTEGER NOT NULL REFERENCES dresses(dress_id),
    sent_at       TEXT NOT NULL,
    due_at        TEXT NOT NULL,          -- standard = sent + 3 days, express = sent + 1 day
    done_at       TEXT,                   -- NULL while in cleaning
    express       INTEGER NOT NULL DEFAULT 0,
    cost          INTEGER NOT NULL,       -- KZT
    status        TEXT NOT NULL           -- in_cleaning, done
);

-- Condition check on return
CREATE TABLE damage_reports (
    report_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id    INTEGER NOT NULL REFERENCES bookings(booking_id),
    severity      TEXT NOT NULL,          -- minor, major
    description   TEXT NOT NULL,
    deduction     INTEGER NOT NULL        -- kept from deposit, KZT
);

-- Requests that could not be served (lost demand)
CREATE TABLE lost_requests (
    request_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    request_date  TEXT NOT NULL,
    event_date    TEXT NOT NULL,
    category      TEXT NOT NULL,
    size          TEXT NOT NULL,
    channel       TEXT NOT NULL,
    reason        TEXT NOT NULL           -- all_booked, no_dress_in_size
);

-- Towns near Astana where the rental delivers (reference table)
CREATE TABLE delivery_zones (
    zone_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    city          TEXT NOT NULL UNIQUE,   -- Kosshy, Karaganda, Kokshetau ...
    distance_km   INTEGER NOT NULL,
    carrier       TEXT NOT NULL,          -- city courier, intercity courier (CDEK)
    transit_days  INTEGER NOT NULL,       -- 0 = same day, 1 = next day
    fee           INTEGER NOT NULL,       -- KZT for one way, paid by the client
    dropoff_point TEXT NOT NULL           -- where the client hands the dress back
);

-- Every trip of a dress outside the showroom: one row for delivery, one for return
CREATE TABLE shipments (
    shipment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id    INTEGER NOT NULL REFERENCES bookings(booking_id),
    zone_id       INTEGER NOT NULL REFERENCES delivery_zones(zone_id),
    direction     TEXT NOT NULL,          -- outbound (to client), return (back to showroom)
    sent_at       TEXT,                   -- NULL until dispatched
    due_at        TEXT NOT NULL,          -- outbound: pickup date, return: return date + transit
    arrived_at    TEXT,                   -- NULL while in transit / not sent
    tracking_code TEXT,
    guide_sent    INTEGER NOT NULL DEFAULT 0,  -- return guide sent to client (1/0)
    shop_cost     INTEGER NOT NULL DEFAULT 0,  -- KZT paid by the shop (e.g. emergency pickup taxi)
    status        TEXT NOT NULL           -- planned, in_transit, arrived
);

-- When a dress is really out of the showroom: for a regional rental the courier
-- days are added before pickup and after return. Used by the availability check.
CREATE VIEW rental_periods AS
SELECT b.booking_id, b.dress_id, b.status,
       date(b.pickup_date, '-' || COALESCE(z.transit_days, 0) || ' days') AS out_date,
       date(b.return_date, '+' || COALESCE(z.transit_days, 0) || ' days') AS back_date,
       z.city
FROM bookings b
LEFT JOIN shipments s ON s.booking_id = b.booking_id AND s.direction = 'outbound'
LEFT JOIN delivery_zones z ON z.zone_id = s.zone_id;
