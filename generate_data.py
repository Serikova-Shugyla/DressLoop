"""
Generates the DressLoop dataset: 12 months of rental history (events 01.12.2025 - 30.11.2026, requests from 01.11.2025)
for an evening dress rental in Astana, plus reservations already taken for
December 2026 - January 2027.

History is simulated the way the business works today (AS-IS): a manager checks a
paper notebook and Instagram Direct, sometimes misses an existing booking (double
booking) and does not leave time for dry cleaning (dress not cleaned in time).

Clients from towns near Astana (Kosshy, Karaganda, Kokshetau ...) get the dress by
intercity taxi and nobody tells them how to send it back, so many dresses come back
late. These trips are stored in shipments; some "not cleaned in time" conflicts are
caused by a late regional return.

Creates dressloop.db (SQLite) and CSV copies of all tables in data/.
Run: python generate_data.py
"""
import csv
import os
import random
import sqlite3
from datetime import date, timedelta

random.seed(7)

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "dressloop.db")
DATA_DIR = os.path.join(BASE, "data")

START = date(2025, 11, 1)      # requests from November (warm-up), analysis from December
LAST_REQUEST = date(2026, 12, 2)
TODAY = date(2026, 12, 3)

SIZES = ["XS", "S", "M", "L", "XL"]
SIZE_W = [0.10, 0.30, 0.35, 0.18, 0.07]

# category: (number of dresses, rental price range, size weights of the stock)
STOCK = {
    "Evening":  (30, (15000, 25000), [3, 9, 9, 6, 3]),
    "Uzatu":    (10, (45000, 70000), [1, 3, 3, 2, 1]),
    "Prom":     (18, (18000, 28000), [2, 6, 5, 4, 1]),
    "National": (10, (25000, 40000), [1, 3, 3, 2, 1]),
}
COLORS = {
    "Evening": ["black", "emerald", "burgundy", "navy", "champagne", "silver"],
    "Uzatu": ["white", "ivory", "red", "gold"],
    "Prom": ["pink", "lilac", "blue", "mint", "peach"],
    "National": ["red", "white", "turquoise", "gold"],
}
NAMES = {
    "Evening": ["Satin gown", "Velvet midi", "Sequin dress", "Silk slip", "Mermaid gown"],
    "Uzatu": ["Uzatu gown", "Embroidered uzatu", "Camzol set"],
    "Prom": ["Tulle prom dress", "Corset prom dress", "A-line prom dress"],
    "National": ["Camzol dress", "Velvet national dress", "Embroidered kazakh dress"],
}

STAFF = [("Aruzhan Bekova", "owner"), ("Dilnaz Omarova", "manager"), ("Kamila Serikova", "manager")]

FIRST = ["Aigerim", "Aliya", "Dana", "Madina", "Assel", "Zhanel", "Kamila", "Aruzhan", "Tomiris",
         "Sabina", "Anel", "Dilnaz", "Karina", "Alina", "Diana", "Aizhan", "Meruert", "Akbota",
         "Indira", "Ayaulym", "Makpal", "Shugyla", "Inkar", "Balnur", "Togzhan", "Moldir"]
LAST = ["Akhmetova", "Nurlanova", "Serikova", "Kassymova", "Zhumabayeva", "Kim", "Ospanova",
        "Bekova", "Tuleuova", "Smagulova", "Abenova", "Yessenova", "Kaliyeva", "Mukhamedzhanova",
        "Sagyndykova", "Iskakova", "Baimukhanova", "Tokhtarova"]
CHANNELS = ["Instagram"] * 11 + ["WhatsApp"] * 6 + ["Walk-in"] * 2 + ["Referral"]


def season(cat, d):
    """Average number of requests per day for a category on a date."""
    m = d.month
    if cat == "Evening":
        k = 2.0
        if m == 12:
            k *= 1.7          # corporate New Year parties
        elif m in (6, 7, 8, 9):
            k *= 1.25         # toi season guests
        elif m in (1, 4):
            k *= 0.75
        return k
    if cat == "Uzatu":
        return 0.45 * {6: 2.0, 7: 2.2, 8: 2.2, 9: 2.0, 10: 1.4, 1: 0.5, 2: 0.5, 3: 0.6}.get(m, 1.0)
    if cat == "National":
        k = 0.5 * {6: 1.8, 7: 1.8, 8: 1.8, 9: 1.6}.get(m, 1.0)
        if m == 3 and 10 <= d.day <= 22:
            k *= 2.5          # Nauryz
        return k
    if cat == "Prom":
        # requests come in April - June for proms at the end of May and in June
        if (m == 4 and d.day >= 15) or m == 5 or (m == 6 and d.day <= 25):
            return 2.6
        return 0.03
    return 0


def prom_event_date(created):
    options = [date(2026, 5, 25), date(2026, 5, 29), date(2026, 5, 30),
               date(2026, 6, 19), date(2026, 6, 20), date(2026, 6, 26), date(2026, 6, 27)]
    future = [o for o in options if o >= created + timedelta(days=3)]
    return random.choice(future) if future else created + timedelta(days=random.randint(5, 20))


def event_type_for(cat, ev):
    if cat == "Prom":
        return "Prom"
    if cat == "Uzatu":
        return "Uzatu"
    if cat == "Evening" and ev.month == 12:
        return random.choice(["Corporate", "Corporate", "Toi", "Other"])
    return random.choice(["Toi", "Toi", "Toi", "Other"])


def poisson(lam):
    # small Poisson sampler without numpy
    L, k, p = 2.718281828 ** (-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


def overlaps(a1, a2, b1, b2):
    return a1 <= b2 and b1 <= a2


# ---------------- regional delivery (towns near Astana) ----------------
# city, km, carrier (TO-BE plan), transit days, fee one way, drop-off point for the return
ZONES = [
    ("Kosshy", 20, "City courier", 0, 2000, "Courier collects at the client's address"),
    ("Talapker", 25, "City courier", 0, 2000, "Courier collects at the client's address"),
    ("Akmol", 35, "City courier", 0, 2500, "Courier collects at the client's address"),
    ("Shortandy", 70, "City courier", 0, 4000, "Courier collects at the client's address"),
    ("Ereymentau", 140, "Intercity courier (CDEK)", 1, 5000, "CDEK pickup point, Ereymentau"),
    ("Temirtau", 200, "Intercity courier (CDEK)", 1, 6000, "CDEK pickup point, Temirtau"),
    ("Stepnogorsk", 200, "Intercity courier (CDEK)", 1, 6000, "CDEK pickup point, Stepnogorsk"),
    ("Karaganda", 220, "Intercity courier (CDEK)", 1, 6000, "CDEK pickup point, Karaganda"),
    ("Shchuchinsk", 230, "Intercity courier (CDEK)", 1, 6500, "CDEK pickup point, Shchuchinsk"),
    ("Kokshetau", 300, "Intercity courier (CDEK)", 1, 7000, "CDEK pickup point, Kokshetau"),
]
ZONE_W = [18, 7, 6, 5, 3, 10, 6, 22, 8, 10]
REGION_P = {"Evening": 0.10, "Uzatu": 0.22, "Prom": 0.08, "National": 0.18}
# AS-IS: the client gets no instructions, so the return is often late (days late)
RETURN_DELAY = [0] * 55 + [1] * 22 + [2] * 13 + [3] * 6 + [4] * 4


def add_regional(cur):
    """Marks part of the bookings as regional and writes their delivery and return trips.
    Uses its own random generator, so the core tables stay exactly as before."""
    rng = random.Random(2026)
    cur.executemany("INSERT INTO delivery_zones(city, distance_km, carrier, transit_days, fee, dropoff_point) "
                    "VALUES (?,?,?,?,?,?)", ZONES)
    D = date.fromisoformat
    rows = cur.execute("""SELECT b.booking_id, b.dress_id, d.category, b.pickup_date, b.return_date, b.status, b.issue,
                                 j.job_id, j.sent_at, j.done_at
                          FROM bookings b JOIN dresses d USING(dress_id)
                          LEFT JOIN cleaning_jobs j ON j.booking_id = b.booking_id
                          WHERE b.status <> 'cancelled' ORDER BY b.dress_id, b.pickup_date""").fetchall()
    bk = [dict(id=r[0], dress=r[1], cat=r[2], pickup=D(r[3]), ret=D(r[4]), status=r[5], issue=r[6], job=r[7],
               sent=D(r[8]) if r[8] else None, done=D(r[9]) if r[9] else None) for r in rows]
    nxt = {}
    for a, b in zip(bk, bk[1:]):
        if a["dress"] == b["dress"]:
            nxt[a["id"]] = b
    prev = {v["id"]: k for k, v in nxt.items()}
    by_id = {b["id"]: b for b in bk}

    regional = {}   # booking_id -> forced return delay or None
    # 1) some "not cleaned in time" conflicts: the previous rental came back late from a region
    for b in bk:
        if b["issue"] == "not_cleaned_in_time" and b["id"] in prev and rng.random() < 0.40:
            p = by_id[prev[b["id"]]]
            if p["status"] == "returned" and p["job"]:
                regional[p["id"]] = rng.choice([1, 2, 2, 3])
    # 2) other regional rentals, past and future (two dresses are with regional clients right now)
    with_client = sorted((b for b in bk if b["status"] == "picked_up"), key=lambda x: x["ret"])[:2]
    for b in bk:
        if b["id"] not in regional and (b in with_client or rng.random() < REGION_P[b["cat"]]):
            regional[b["id"]] = None

    for bid, forced in regional.items():
        b = by_id[bid]
        zi = rng.choices(range(len(ZONES)), ZONE_W)[0]
        city, km, carrier, transit, fee, _ = ZONES[zi]
        zone_id = zi + 1
        # outbound trip: AS-IS the dress goes with an intercity taxi driver the day before pickup
        sent_out = b["pickup"] - timedelta(days=transit)
        if b["status"] == "reserved" and sent_out >= TODAY:
            cur.execute("INSERT INTO shipments(booking_id, zone_id, direction, sent_at, due_at, arrived_at, status) "
                        "VALUES (?,?, 'outbound', NULL, ?, NULL, 'planned')", (bid, zone_id, b["pickup"].isoformat()))
            cur.execute("INSERT INTO shipments(booking_id, zone_id, direction, sent_at, due_at, arrived_at, status) "
                        "VALUES (?,?, 'return', NULL, ?, NULL, 'planned')",
                        (bid, zone_id, (b["ret"] + timedelta(days=transit)).isoformat()))
            continue
        arr_out = b["pickup"] + timedelta(days=1) if rng.random() < 0.10 else b["pickup"]
        cur.execute("INSERT INTO shipments(booking_id, zone_id, direction, sent_at, due_at, arrived_at, status) "
                    "VALUES (?,?, 'outbound', ?, ?, ?, 'arrived')",
                    (bid, zone_id, sent_out.isoformat(), b["pickup"].isoformat(), arr_out.isoformat()))
        due_back = b["ret"] + timedelta(days=transit)
        if b["status"] != "returned":           # dress is with the client now
            cur.execute("INSERT INTO shipments(booking_id, zone_id, direction, sent_at, due_at, arrived_at, status) "
                        "VALUES (?,?, 'return', NULL, ?, NULL, 'planned')", (bid, zone_id, due_back.isoformat()))
            continue
        delay = forced if forced is not None else rng.choice(RETURN_DELAY)
        if forced is None and b["job"] and b["done"]:
            # a random late return must not create a conflict that is not in the data
            n = nxt.get(bid)
            limit = (TODAY - b["done"]).days - 1
            if n:
                limit = min(limit, (n["pickup"] - b["done"]).days)
            delay = max(0, min(delay, limit))
        sent_back = b["ret"] + timedelta(days=delay)
        arrived = sent_back + timedelta(days=transit)
        cost = 0
        if delay >= 2 and rng.random() < 0.6:   # owner sends a taxi to collect the dress
            cost = 6000 if transit == 0 else 12000
        cur.execute("INSERT INTO shipments(booking_id, zone_id, direction, sent_at, due_at, arrived_at, shop_cost, status) "
                    "VALUES (?,?, 'return', ?, ?, ?, ?, 'arrived')",
                    (bid, zone_id, sent_back.isoformat(), due_back.isoformat(), arrived.isoformat(), cost))
        shift = (arrived - b["ret"]).days
        if shift and b["job"]:   # dry cleaning starts only when the dress is back
            cur.execute("""UPDATE cleaning_jobs SET sent_at = date(sent_at, ?), due_at = date(due_at, ?),
                           done_at = CASE WHEN done_at IS NULL THEN NULL ELSE date(done_at, ?) END
                           WHERE job_id = ?""", (f"+{shift} days",) * 3 + (b["job"],))
            cur.execute("UPDATE cleaning_jobs SET done_at = NULL, status = 'in_cleaning' WHERE job_id = ? AND done_at >= ?",
                        (b["job"], TODAY.isoformat()))


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
        cur.executescript(f.read())

    cur.executemany("INSERT INTO staff(full_name, role) VALUES (?,?)", STAFF)

    # ---- dresses ----
    dresses = []  # dict per dress
    n = 0
    for cat, (count, (pmin, pmax), size_counts) in STOCK.items():
        for size, sc in zip(SIZES, size_counts):
            for _ in range(sc):
                n += 1
                price = random.randrange(pmin, pmax + 1, 1000)
                purchase = price * random.randint(5, 8)
                pdate = date(2025, random.randint(6, 10), random.randint(1, 28))
                if cat == "Prom" and random.random() < 0.3:
                    pdate = date(2026, 4, random.randint(1, 10))  # bought before prom season
                d = {"id": n, "cat": cat, "size": size, "price": price, "pdate": pdate, "busy": []}
                dresses.append(d)
                cur.execute(
                    "INSERT INTO dresses(code, name, category, size, color, purchase_price, rental_price, deposit, purchase_date) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"D{n:03d}", random.choice(NAMES[cat]), cat, size, random.choice(COLORS[cat]),
                     purchase, price, max(20000, price), pdate.isoformat()))

    # ---- requests -> bookings or lost requests ----
    customers = []
    phones = set()

    def get_customer(day, channel):
        if customers and random.random() < 0.25:
            return random.choice(customers)
        while True:
            p = f"+7 7{random.choice(['01','02','05','07','47','77'])} {random.randint(100,999)} {random.randint(1000,9999)}"
            if p not in phones:
                phones.add(p)
                break
        cur.execute("INSERT INTO customers(full_name, phone, source, created_at) VALUES (?,?,?,?)",
                    (f"{random.choice(FIRST)} {random.choice(LAST)}", p, channel, day.isoformat()))
        customers.append(cur.lastrowid)
        return cur.lastrowid

    bookings = []  # dicts
    d = START
    while d <= LAST_REQUEST:
        for cat in STOCK:
            for _ in range(poisson(season(cat, d))):
                size = random.choices(SIZES, SIZE_W)[0]
                channel = random.choice(CHANNELS)
                if cat == "Prom":
                    ev = prom_event_date(d)
                elif cat == "Uzatu":
                    ev = d + timedelta(days=random.randint(10, 45))
                else:
                    ev = d + timedelta(days=random.randint(2, 21))
                pickup, ret = ev - timedelta(days=1), ev + timedelta(days=1)

                cands = [x for x in dresses if x["cat"] == cat and x["size"] == size and x["pdate"] <= d]
                if not cands:
                    cur.execute("INSERT INTO lost_requests(request_date, event_date, category, size, channel, reason) "
                                "VALUES (?,?,?,?,?, 'no_dress_in_size')", (d.isoformat(), ev.isoformat(), cat, size, channel))
                    continue
                random.shuffle(cands)
                # AS-IS rule in the notebook: dress is free if dates do not overlap, plus only 1 day for cleaning
                free = [x for x in cands if not any(overlaps(pickup, ret, b1, b2 + timedelta(days=1)) for b1, b2 in x["busy"])]
                past_event = pickup < TODAY
                mistake = False
                if free:
                    chosen = free[0]
                    if past_event and random.random() < 0.03:
                        busy = [x for x in cands if x not in free]
                        if busy:
                            chosen, mistake = busy[0], True
                elif past_event and random.random() < 0.10:
                    chosen, mistake = cands[0], True   # manager misread the notebook
                else:
                    cur.execute("INSERT INTO lost_requests(request_date, event_date, category, size, channel, reason) "
                                "VALUES (?,?,?,?,?, 'all_booked')", (d.isoformat(), ev.isoformat(), cat, size, channel))
                    continue

                chosen["busy"].append((pickup, ret))
                bookings.append({
                    "dress": chosen, "customer": get_customer(d, channel), "staff": random.choice([1, 2, 2, 3, 3]),
                    "created": d, "event_type": event_type_for(cat, ev), "event": ev, "pickup": pickup,
                    "ret": ret, "channel": channel, "price": chosen["price"],
                    "issue": "double_booking" if mistake else None,
                })
        d += timedelta(days=1)

    # ---- statuses, cleaning, conflicts caused by cleaning ----
    for b in bookings:
        b["cancelled"] = b["issue"] is None and random.random() < 0.05
    by_dress = {}
    for b in bookings:
        by_dress.setdefault(b["dress"]["id"], []).append(b)

    cleaning_rows = []
    for dress_id, lst in by_dress.items():
        lst.sort(key=lambda x: x["pickup"])
        prev_done = None
        for b in lst:
            if b["cancelled"]:
                continue
            # previous rental of this dress not back from dry cleaning yet
            if b["issue"] is None and prev_done is not None and b["pickup"] < prev_done and b["pickup"] < TODAY:
                b["issue"] = "not_cleaned_in_time"
            if b["issue"] == "double_booking":
                b["resolution"] = random.choice(["substitute_discount"] * 3 + ["refund"] * 2)
            elif b["issue"] == "not_cleaned_in_time":
                b["resolution"] = random.choice(["express_cleaning"] * 3 + ["substitute_discount"])
            else:
                b["resolution"] = None
            if b["resolution"] == "refund":
                continue  # client did not get a dress, no cleaning
            if b["ret"] < TODAY:
                express = b["resolution"] == "express_cleaning"
                dur = random.choice([1, 2, 2, 2, 3, 3, 4])  # partner dry cleaner, no fixed deadline today
                sent = b["ret"]
                done = sent + timedelta(days=dur)
                cleaning_rows.append((b, sent, sent + timedelta(days=3), done if done < TODAY else None,
                                      0, 5000 if b["dress"]["cat"] != "Uzatu" else 9000))
                prev_done = done
            else:
                prev_done = None

    # ---- write bookings ----
    for b in bookings:
        prepay_share = 0.5 if b["channel"] in ("Walk-in", "Referral") or random.random() < 0.35 else 0
        prepayment = int(b["price"] * prepay_share)
        if b["cancelled"]:
            status, paid = "cancelled", prepayment
        elif b["pickup"] >= TODAY:
            status, paid = "reserved", prepayment
        elif b["ret"] >= TODAY:
            status, paid = "picked_up", b["price"]
        else:
            status, paid = "returned", b["price"]
        res = b.get("resolution")
        if res == "substitute_discount":
            paid = int(b["price"] * 0.6)
        elif res == "refund":
            status, paid = "cancelled", 0
        cur.execute(
            "INSERT INTO bookings(dress_id, customer_id, staff_id, created_at, event_type, event_date, pickup_date, "
            "return_date, channel, status, rental_price, prepayment, amount_paid, issue, resolution) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (b["dress"]["id"], b["customer"], b["staff"], b["created"].isoformat(), b["event_type"],
             b["event"].isoformat(), b["pickup"].isoformat(), b["ret"].isoformat(), b["channel"], status,
             b["price"], prepayment, paid, b["issue"], res))
        b["id"] = cur.lastrowid

    for b, sent, due, done, express, cost in cleaning_rows:
        if b.get("resolution") == "express_cleaning":
            cost += 8000
        cur.execute("INSERT INTO cleaning_jobs(booking_id, dress_id, sent_at, due_at, done_at, express, cost, status) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (b["id"], b["dress"]["id"], sent.isoformat(), due.isoformat(),
                     done.isoformat() if done else None, express, cost, "done" if done else "in_cleaning"))
        r = random.random()
        if r < 0.08:
            cur.execute("INSERT INTO damage_reports(booking_id, severity, description, deduction) VALUES (?,?,?,?)",
                        (b["id"], "minor", random.choice(["Small stain", "Loose beads", "Torn hem", "Broken zipper"]),
                         random.randrange(5000, 15001, 1000)))
        elif r < 0.10:
            cur.execute("INSERT INTO damage_reports(booking_id, severity, description, deduction) VALUES (?,?,?,?)",
                        (b["id"], "major", random.choice(["Wine stain on skirt", "Torn lace", "Burn mark"]),
                         random.randrange(30000, 60001, 5000)))

    add_regional(cur)
    # the date the data was simulated for; the app moves all dates forward to the real today at start
    cur.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    cur.execute("INSERT OR REPLACE INTO meta VALUES('data_today', ?)", (TODAY.isoformat(),))
    con.commit()
    for t in ["staff", "customers", "dresses", "bookings", "cleaning_jobs", "damage_reports", "lost_requests",
              "delivery_zones", "shipments"]:
        rows = cur.execute(f"SELECT * FROM {t}").fetchall()
        cols = [c[0] for c in cur.description]
        with open(os.path.join(DATA_DIR, f"{t}.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        print(f"{t:15s} {len(rows):5d} rows")
    con.close()


if __name__ == "__main__":
    main()
