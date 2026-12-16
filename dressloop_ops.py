"""DressLoop final-exam add-on 2: suppliers, stock of consumables, low-stock alerts, reorder suggestions,
purchase orders (receiving updates stock) and a CRM screen."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from i18n import t

from dressloop_exam import con

BAG, LABEL = "Garment bag", "Return label"
CAPACITY_4W = 2          # events one dress can serve in 4 weeks (3 days out + 3 days cleaning, events mostly at weekends)


def forecast_total():
    """AI demand forecast (all requests, next 4 weeks); 0 if the model cannot run."""
    try:
        from forecast import next_weeks_total
        return next_weeks_total()
    except Exception:
        return 0


def migrate_ops():
    c = con()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS suppliers(supplier_id INTEGER PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL,
        phone TEXT, lead_time_days INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS purchase_orders(po_id INTEGER PRIMARY KEY AUTOINCREMENT, supplier_id INTEGER REFERENCES suppliers(supplier_id),
        item TEXT NOT NULL, category TEXT, size TEXT, qty INTEGER NOT NULL, status TEXT NOT NULL,
        ordered_at TEXT NOT NULL, expected_at TEXT NOT NULL, received_at TEXT);
    CREATE TABLE IF NOT EXISTS inventory_items(item_id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, qty INTEGER NOT NULL,
        reorder_level INTEGER NOT NULL, supplier_id INTEGER REFERENCES suppliers(supplier_id));""")
    if not c.execute("SELECT 1 FROM suppliers").fetchone():
        kinds = [("dress", 8, (10, 21)), ("cleaner", 3, (2, 3)), ("courier", 3, (1, 2)), ("packaging", 6, (3, 7))]
        names = ["Zhibek", "Aruzhan", "Nur", "Altyn", "Samal", "Astana", "Dala", "Kamila", "Silk Road", "Lotos"]
        i = 0
        for kind, n, (lo, hi) in kinds:
            for k in range(n):
                i += 1
                c.execute("INSERT INTO suppliers VALUES(?,?,?,?,?)", (i, f"{names[(i * 3) % 10]} {kind.title()} {i}", kind,
                          f"+7 700 000 {1000 + i}", lo + (k * 5) % (hi - lo + 1)))
        pk = c.execute("SELECT supplier_id FROM suppliers WHERE type='packaging' ORDER BY lead_time_days LIMIT 1").fetchone()[0]
        c.executemany("INSERT INTO inventory_items(name,qty,reorder_level,supplier_id) VALUES(?,?,?,?)",
                      [(BAG, 11, 10, pk), (LABEL, 40, 25, pk), ("Hanger", 80, 30, pk)])
        for k in range(20):  # history of past purchases
            d = date.today() - timedelta(30 + k * 12)
            c.execute("""INSERT INTO purchase_orders(supplier_id,item,category,size,qty,status,ordered_at,expected_at,received_at)
                VALUES(?,?,?,?,?,'received',?,?,?)""", (1 + k % 8, "Dress", ["Evening", "Prom", "Uzatu", "National"][k % 4],
                      ["S", "M", "L"][k % 3], 1 + k % 3, d.isoformat(), (d + timedelta(14)).isoformat(), (d + timedelta(14)).isoformat()))
    c.commit()
    c.close()


def best_supplier(c, kind):
    return c.execute("SELECT * FROM suppliers WHERE type=? ORDER BY lead_time_days LIMIT 1", (kind,)).fetchone()


def alerts(c):
    """Low-stock alerts with a reorder suggestion (what, how many, which supplier, how fast)."""
    out = []
    for r in c.execute("SELECT * FROM inventory_items WHERE qty<=reorder_level").fetchall():
        if c.execute("SELECT 1 FROM purchase_orders WHERE item=? AND status='ordered'", (r["name"],)).fetchone():
            continue
        s = c.execute("SELECT * FROM suppliers WHERE supplier_id=?", (r["supplier_id"],)).fetchone()
        out.append(dict(item=r["name"], category=None, size=None, qty=r["reorder_level"] * 3 - r["qty"], supplier=s,
                        why=t("{0}: {1} left, reorder level {2}").format(t(r['name']), r['qty'], r['reorder_level'])))
    # dresses: lost demand (refused requests) + AI forecast of demand for the next 4 weeks
    fc_total = forecast_total()
    seg = c.execute("""WITH r AS (SELECT d.category, d.size FROM bookings b JOIN dresses d USING(dress_id)
                                  WHERE b.created_at >= date('now', '-180 days')
                                  UNION ALL
                                  SELECT category, size FROM lost_requests WHERE request_date >= date('now', '-180 days'))
                       SELECT category, size, COUNT(*) n FROM r GROUP BY 1, 2""").fetchall()
    all_req = sum(r["n"] for r in seg) or 1
    lost = {(r["category"], r["size"]): r["n"] for r in c.execute(
        """SELECT category, size, COUNT(*) n FROM lost_requests WHERE request_date >= date('now', '-180 days')
           GROUP BY 1, 2""").fetchall()}
    rows = []
    for r in seg:
        key = (r["category"], r["size"])
        units = c.execute("SELECT COUNT(*) FROM dresses WHERE category=? AND size=? AND status='active'", key).fetchone()[0]
        expected = fc_total * r["n"] / all_req                 # AI forecast split by the segment's share of demand
        capacity = units * CAPACITY_4W                          # one dress serves about 2 events in 4 weeks
        refused = lost.get(key, 0)
        if refused >= 5 or expected - capacity >= 2 * CAPACITY_4W:     # forecast alone: at least 2 dresses short
            need = max(refused // 6, round((expected - capacity) / CAPACITY_4W))
            rows.append((key, units, expected, capacity, refused, min(4, max(1, need))))
    rows.sort(key=lambda x: (-x[4], -x[2]))
    for (cat, size), units, expected, capacity, refused, qty in rows:
        if c.execute("SELECT 1 FROM purchase_orders WHERE category=? AND size=? AND status='ordered'",
                     (cat, size)).fetchone():
            continue
        out.append(dict(item="Dress", category=cat, size=size, qty=qty, supplier=best_supplier(c, "dress"),
                        why=t("{0} {1}: {2} refused requests in 180 days, only {3} in stock; AI forecast ≈ {4} requests in the next 4 weeks vs capacity ≈ {5}").format(
                            t(cat), size, refused, units, f"{expected:.0f}", capacity)))
    return out


def receive(c, po):
    if po["item"] == "Dress":
        tpl = c.execute("SELECT * FROM dresses WHERE category=? ORDER BY (size=?) DESC, dress_id LIMIT 1",
                        (po["category"], po["size"])).fetchone()
        for _ in range(po["qty"]):
            nid = (c.execute("SELECT MAX(dress_id) FROM dresses").fetchone()[0] or 0) + 1
            c.execute("""INSERT INTO dresses(code,name,category,size,color,purchase_price,rental_price,deposit,purchase_date,status)
                         VALUES(?,?,?,?,?,?,?,?,?,'active')""",
                      (f"D{nid:03d}", tpl["name"], po["category"], po["size"], tpl["color"], tpl["purchase_price"],
                       tpl["rental_price"], tpl["deposit"], date.today().isoformat()))
    else:
        c.execute("UPDATE inventory_items SET qty=qty+? WHERE name=?", (po["qty"], po["item"]))
    c.execute("UPDATE purchase_orders SET status='received', received_at=? WHERE po_id=?", (date.today().isoformat(), po["po_id"]))


def df(c, sql, p=()):
    return pd.DataFrame([dict(r) for r in c.execute(sql, p).fetchall()])


def supply_page():
    """Manager screen: alerts + reorder, suppliers with delivery days, purchase orders, stock."""
    c = con()
    st.header(t("Supply chain"))
    t1, t2, t3, t4 = st.tabs([t("Low-stock alerts"), t("Suppliers"), t("Purchase orders"), t("Stock")])
    with t1:
        al = alerts(c)
        if not al:
            st.success(t("Stock is OK. No alerts."))
        for i, a in enumerate(al):
            s = a["supplier"]
            if a["category"]:
                st.warning(t("DEMAND > STOCK: {0}").format(a['why']))
            else:
                st.error(t("LOW STOCK: {0}").format(a['why']))
            st.write(t("Reorder suggestion: buy **{0} × {1}").format(a['qty'], t(a['item'])) + (f" {t(a['category'])} {a['size']}" if a["category"] else "")
                     + t("** from **{0}**, delivery {1} days (expected {2})").format(s['name'], s['lead_time_days'], (date.today() + timedelta(s['lead_time_days'])).isoformat()))
            if st.button(t("Create purchase order"), key=f"po{i}"):
                c.execute("""INSERT INTO purchase_orders(supplier_id,item,category,size,qty,status,ordered_at,expected_at)
                    VALUES(?,?,?,?,?,'ordered',?,?)""", (s["supplier_id"], a["item"], a["category"], a["size"], a["qty"],
                          date.today().isoformat(), (date.today() + timedelta(s["lead_time_days"])).isoformat()))
                c.commit()
                st.rerun()
    with t2:
        st.dataframe(df(c, "SELECT name AS Supplier, type AS Type, phone AS Phone, lead_time_days AS 'Delivery days' "
                           "FROM suppliers ORDER BY type, lead_time_days"), hide_index=True)
    with t3:
        for po in c.execute("SELECT * FROM purchase_orders WHERE status='ordered'").fetchall():
            st.write(t("#{0} · {1} × {2} {3} {4} · expected {5}").format(po['po_id'], po['qty'], po['item'], po['category'] or '', po['size'] or '', po['expected_at']))
            if st.button(t("Mark received"), key=f"rc{po['po_id']}"):
                receive(c, po)
                c.commit()
                st.rerun()
        st.dataframe(df(c, "SELECT po_id, item, category, size, qty, status, ordered_at, expected_at FROM purchase_orders ORDER BY po_id DESC LIMIT 30"),
                     hide_index=True)
    with t4:
        st.dataframe(df(c, "SELECT name AS Item, qty AS Quantity, reorder_level AS 'Reorder level' FROM inventory_items"), hide_index=True)
        st.dataframe(df(c, "SELECT category AS Category, size AS Size, COUNT(*) AS Dresses FROM dresses WHERE status='active' GROUP BY 1, 2"),
                     hide_index=True)
    c.close()


def crm_page():
    """Customer groups, order history per customer."""
    c = con()
    st.header(t("CRM"))
    g = df(c, """SELECT c.customer_id, c.full_name AS Client, c.phone AS Phone, c.source AS Source,
        COUNT(b.booking_id) AS Rentals,
        CASE WHEN COUNT(b.booking_id)>=4 THEN 'VIP' WHEN COUNT(b.booking_id)>=2 THEN 'Repeat' ELSE 'New' END AS "Group"
        FROM customers c LEFT JOIN bookings b ON b.customer_id=c.customer_id AND b.status<>'cancelled'
        GROUP BY c.customer_id""")
    cnt = g["Group"].value_counts()
    for col, name in zip(st.columns(3), ["New", "Repeat", "VIP"]):
        col.metric(t(name), int(cnt.get(name, 0)))
    st.caption(t("Groups by number of rentals: New 0-1, Repeat 2-3, VIP 4+. Repeat and VIP get an automatic -10% promo in the web shop and in the showroom booking."))
    q = st.text_input(t("Find a client (name or phone)"))
    if q:
        g = g[g["Client"].str.contains(q, case=False) | g["Phone"].str.contains(q, regex=False)]
    st.dataframe(g.drop(columns=["customer_id"]).sort_values("Rentals", ascending=False).head(50), hide_index=True)
    if q and len(g) == 1:
        st.subheader(t("Order history"))
        st.dataframe(df(c, """SELECT b.booking_id AS Order_no, d.code AS Dress, b.event_date AS Event, b.status AS Status,
            b.channel AS Channel, b.amount_paid AS Paid FROM bookings b JOIN dresses d USING(dress_id)
            WHERE b.customer_id=? ORDER BY b.event_date DESC""", (int(g.iloc[0]["customer_id"]),)), hide_index=True)
    c.close()
