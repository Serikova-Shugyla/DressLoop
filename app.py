"""
DressLoop - prototype information system for an evening dress rental in Astana
Sections: booking, showroom pickup and return, regional delivery, dry cleaning, dashboard, AI forecast
Run: streamlit run app.py
"""
import os
import sqlite3
from datetime import date, timedelta

import pandas as pd
import streamlit as st

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "dressloop.db")

CLEANING_DAYS = 3        # standard dry cleaning: dress blocked 3 days after it is back
EXPRESS_DAYS = 1         # express cleaning: 1 day, extra cost
EXPRESS_COST = 8000
LATE_FEE = 5000          # per day, kept from the deposit if a regional return is late (TO-BE rule)
PINK, DARK_PINK, GREY = "#d98fa6", "#b5527a", "#8c8c8c"
CATEGORIES = ["Evening", "Uzatu", "Prom", "National"]
SIZES = ["XS", "S", "M", "L", "XL"]
CHANNELS = ["Instagram", "WhatsApp", "Walk-in", "Referral"]

CSS = """
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
h1, h2, h3 {letter-spacing: -0.01em;}
.dl-banner {background: linear-gradient(90deg, #fbe3ea 0%, #fff 100%); border-left: 6px solid #d98fa6;
            border-radius: 10px; padding: 14px 20px; margin-bottom: 18px;}
.dl-banner b {font-size: 1.35rem; color: #7a2e4b;}
.dl-banner span {color: #555; font-size: 0.95rem;}
.kpi {border: 1px solid #f0d3dd; border-radius: 12px; padding: 14px 16px; background: #fff; height: 100%;}
.kpi .t {font-size: 0.85rem; color: #666;}
.kpi .v {font-size: 1.9rem; font-weight: 700; color: #222; line-height: 1.25;}
.kpi .g {font-size: 0.8rem; color: #888;}
.kpi .ok {color: #2e7d4f; font-weight: 600;} .kpi .bad {color: #b5314c; font-weight: 600;}
.guide {background: #fbf4f6; border: 1px dashed #d98fa6; border-radius: 10px; padding: 12px 16px;
        white-space: pre-wrap; font-size: 0.92rem;}
</style>
"""


# ---------- database helpers ----------
def conn():
    c = sqlite3.connect(DB_PATH)
    c.execute("PRAGMA foreign_keys = ON")
    return c


def q(sql, params=()):
    with conn() as c:
        return pd.read_sql_query(sql, c, params=params)


def run(sql, params=()):
    with conn() as c:
        cur = c.execute(sql, params)
        c.commit()
        return cur.lastrowid


def today():
    return date.today()


def fmt(n):
    return f"{int(n):,}".replace(",", " ")


def banner(title, text):
    st.markdown(f'<div class="dl-banner"><b>{title}</b><br><span>{text}</span></div>', unsafe_allow_html=True)


def zones():
    return q("SELECT * FROM delivery_zones ORDER BY distance_km")


# ---------- business rule: availability with cleaning buffer and courier days ----------
def blocking(dress_id, out_date, back_date, buffer_days=CLEANING_DAYS):
    """Bookings and cleaning jobs that make the dress unavailable between out_date and back_date.
    out_date / back_date already include courier days for a regional rental (view rental_periods).
    After every return the dress needs buffer_days for dry cleaning before it can leave again."""
    o, b = out_date.isoformat(), back_date.isoformat()
    bk = q(f"""SELECT booking_id, out_date, back_date, city FROM rental_periods
               WHERE dress_id = ? AND status IN ('reserved','picked_up','returned')
                 AND out_date <= date(?, '+{buffer_days} days')
                 AND date(back_date, '+{buffer_days} days') >= ?""", (int(dress_id), b, o))
    cl = q("""SELECT job_id, due_at FROM cleaning_jobs
              WHERE dress_id = ? AND status = 'in_cleaning' AND due_at >= ?""", (int(dress_id), o))
    return bk, cl


def availability_table(category, size, out_date, back_date, buffer_days):
    dresses = q("""SELECT dress_id, code, name, color, rental_price, deposit FROM dresses
                   WHERE category = ? AND size = ? AND status = 'active' ORDER BY code""", (category, size))
    rows = []
    for d in dresses.itertuples():
        bk, cl = blocking(d.dress_id, out_date, back_date, buffer_days)
        if not bk.empty:
            x = bk.iloc[0]
            where = f" ({x.city})" if isinstance(x.city, str) else ""
            reason = f"Out {x.out_date} - {x.back_date}{where}, +{buffer_days} days cleaning"
        elif not cl.empty:
            reason = f"In dry cleaning until {cl.iloc[0].due_at}"
        else:
            reason = ""
        rows.append({"dress_id": d.dress_id, "Code": d.code, "Dress": d.name, "Color": d.color,
                     "Price": d.rental_price, "Deposit": d.deposit,
                     "Status": "Available" if not reason else "Blocked", "Reason": reason})
    return pd.DataFrame(rows)


def return_guide(name, code, dress, ret, zone, tracking, greet=True):
    """Text the client gets on WhatsApp: how, when and where to send the dress back."""
    send_by = ret.strftime("%d.%m.%Y")
    if zone["transit_days"] == 0:
        how = f"Our courier comes to your address in {zone['city']} on {send_by} between 10:00 and 14:00."
    else:
        how = f"Hand the dress in at the {zone['dropoff_point']} on {send_by} before 18:00."
    return ((f"Hello, {name}! " if greet else "") + f"Return guide for dress {code} ({dress}).\n"
            f"1. When: {send_by}, the day after your event.\n"
            f"2. How: {how}\n"
            f"3. Tracking code: {tracking}. Return delivery is already paid.\n"
            f"4. Pack the dress in our garment bag with all accessories. Do not wash or iron it.\n"
            f"5. Deposit comes back to your Kaspi within 1 day after we check the dress. "
            f"Each day of delay costs {fmt(LATE_FEE)} KZT from the deposit.\n"
            f"Questions: write to us on WhatsApp.")


# ---------- page 1: availability and booking ----------
def page_booking():
    st.header("Availability and booking")
    if "msg" in st.session_state:
        st.success(st.session_state.pop("msg"))
        st.markdown(f'<div class="guide">{st.session_state.pop("sms")}</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    category = c1.selectbox("Category", CATEGORIES)
    size = c2.selectbox("Size", SIZES, index=2)
    event = c3.date_input("Event date", value=today() + timedelta(days=7), min_value=today())
    express = c4.checkbox("Express cleaning before", help="Dress can leave 1 day after it is back, +8 000 KZT")
    d1, d2 = st.columns([1, 2])
    mode = d1.radio("Fulfilment", ["Showroom pickup", "Delivery to a town"], horizontal=False)
    zone = None
    if mode == "Delivery to a town":
        z = zones()
        city = d2.selectbox("Town", z.city, format_func=lambda c: (
            lambda r: f"{c} - {r.distance_km} km, {r.carrier}, {fmt(r.fee)} KZT one way")(z.set_index('city').loc[c]))
        zone = z.set_index("city").loc[city].to_dict() | {"city": city}
    buffer_days = EXPRESS_DAYS if express else CLEANING_DAYS
    pickup, ret = event - timedelta(days=1), event + timedelta(days=1)
    transit = int(zone["transit_days"]) if zone else 0
    out_date, back_date = pickup - timedelta(days=transit), ret + timedelta(days=transit)
    if zone:
        st.caption(f"Courier leaves {out_date}, client gets the dress {pickup}, sends it back {ret}, "
                   f"dress is in the showroom {back_date}. Then {buffer_days} day(s) of dry cleaning.")
    else:
        st.caption(f"Pickup {pickup}, return {ret}. A dress is blocked {buffer_days} day(s) after each return for dry cleaning.")

    table = availability_table(category, size, out_date, back_date, buffer_days)
    if table.empty:
        st.warning("No dresses of this category and size in stock.")
        free = table
    else:
        st.dataframe(table.drop(columns=["dress_id"]), hide_index=True, width="stretch")
        free = table[table.Status == "Available"]

    if free.empty:
        st.error("No available dress for these dates. Record the request so the owner sees lost demand.")
        alt = []
        for s in SIZES:
            if s != size:
                t = availability_table(category, s, out_date, back_date, buffer_days)
                if not t.empty and (t.Status == "Available").any():
                    alt.append(s)
        if alt:
            st.info("Available in other sizes: " + ", ".join(alt))
        channel = st.selectbox("Request channel", CHANNELS, key="lost_ch")
        if st.button("Record lost request"):
            run("INSERT INTO lost_requests(request_date, event_date, category, size, channel, reason) "
                "VALUES (?,?,?,?,?, 'all_booked')", (today().isoformat(), event.isoformat(), category, size, channel))
            st.success("Lost request saved.")
        return

    st.subheader("New booking")
    labels = {r.dress_id: f"{r.Code} - {r.Dress}, {r.Color}, {fmt(r.Price)} KZT" for r in free.itertuples()}
    with st.form("booking", clear_on_submit=True):
        dress_id = st.selectbox("Dress", list(labels), format_func=lambda x: labels[x])
        f0, f00 = st.columns(2)
        phone = f0.text_input("Client phone", placeholder="+7 701 123 4567")
        name = f00.text_input("Client name (for a new client)")
        f1, f2, f3 = st.columns(3)
        event_type = f1.selectbox("Event", ["Toi", "Uzatu", "Prom", "Corporate", "Other"])
        channel = f2.selectbox("Channel", CHANNELS)
        staff = q("SELECT staff_id, full_name FROM staff")
        staff_id = f3.selectbox("Manager", staff.staff_id,
                                format_func=lambda x: staff.set_index("staff_id").loc[x, "full_name"])
        prepaid = st.checkbox("50% prepayment received (Kaspi)" + (" + delivery both ways" if zone else ""))
        ok = st.form_submit_button("Book")
    if not ok:
        return
    row = free[free.dress_id == dress_id].iloc[0]
    phone = phone.strip()
    if not phone:
        st.error("Enter the client phone.")
        return
    if not prepaid:
        st.error("Booking is confirmed only after 50% prepayment.")
        return
    bk, cl = blocking(dress_id, out_date, back_date, buffer_days)   # check again just before saving
    if not bk.empty or not cl.empty:
        st.error("This dress was just booked by another manager. Choose another dress.")
        return
    cust = q("SELECT customer_id, full_name FROM customers WHERE phone = ?", (phone,))
    if cust.empty:
        if not name.strip():
            st.error("New client - enter the name.")
            return
        cid = run("INSERT INTO customers(full_name, phone, source, created_at) VALUES (?,?,?,?)",
                  (name.strip(), phone, channel, today().isoformat()))
        who = name.strip()
    else:
        cid, who = int(cust.iloc[0, 0]), cust.iloc[0, 1]
    price = int(row.Price)
    bid = run("""INSERT INTO bookings(dress_id, customer_id, staff_id, created_at, event_type, event_date, pickup_date,
                 return_date, channel, status, rental_price, prepayment, amount_paid)
                 VALUES (?,?,?,?,?,?,?,?,?, 'reserved', ?, ?, ?)""",
              (int(dress_id), cid, int(staff_id), today().isoformat(), event_type, event.isoformat(),
               pickup.isoformat(), ret.isoformat(), channel, price, price // 2, price // 2))
    text = (f"Hello, {who}! Dress {row.Code} ({row.Dress}) is reserved for you. "
            f"Prepayment received: {fmt(price // 2)} KZT. Deposit: {fmt(row.Deposit)} KZT.\n")
    if zone:
        tracking = f"DL{bid:05d}R"
        run("""INSERT INTO shipments(booking_id, zone_id, direction, due_at, status)
               VALUES (?,?, 'outbound', ?, 'planned')""", (bid, int(zone["zone_id"]), pickup.isoformat()))
        run("""INSERT INTO shipments(booking_id, zone_id, direction, due_at, tracking_code, guide_sent, status)
               VALUES (?,?, 'return', ?, ?, 1, 'planned')""",
            (bid, int(zone["zone_id"]), back_date.isoformat(), tracking))
        text += (f"Delivery to {zone['city']}: you get the dress on {pickup}.\n\n"
                 + return_guide(who, row.Code, row.Dress, ret, zone, tracking, greet=False))
    else:
        text += f"Pickup in the showroom: {pickup}, return: {ret}."
    st.session_state["msg"] = f"Booked: {row.Code} for {who}" + (f", delivery to {zone['city']}." if zone else ".")
    st.session_state["sms"] = text
    st.rerun()


# ---------- page 2: showroom pickup and return ----------
def page_pickup_return():
    st.header("Pickup and return")
    t1, t2 = st.tabs(["Pickups in the showroom", "Returns and condition check"])
    with t1:
        df = q("""SELECT b.booking_id, b.pickup_date, d.dress_id, d.code, d.name, c.full_name, c.phone,
                         b.rental_price, b.prepayment, d.deposit
                  FROM bookings b JOIN dresses d USING(dress_id) JOIN customers c USING(customer_id)
                  WHERE b.status = 'reserved' AND b.pickup_date <= ?
                    AND b.booking_id NOT IN (SELECT booking_id FROM shipments)
                  ORDER BY b.pickup_date""", (today().isoformat(),))
        st.write(f"Dresses to give out today: **{len(df)}**")
        if not df.empty:
            st.dataframe(df[["pickup_date", "code", "name", "full_name", "phone", "rental_price", "prepayment", "deposit"]]
                         .rename(columns={"pickup_date": "Pickup", "code": "Code", "name": "Dress", "full_name": "Client",
                                          "phone": "Phone", "rental_price": "Price", "prepayment": "Prepaid",
                                          "deposit": "Deposit"}), hide_index=True, width="stretch")
            labels = {r.booking_id: f"{r.code} - {r.full_name}" for r in df.itertuples()}
            bid = st.selectbox("Booking", list(labels), format_func=lambda x: labels[x], key="pickup_booking")
            r = df[df.booking_id == bid].iloc[0]
            cl = q("SELECT due_at FROM cleaning_jobs WHERE dress_id = ? AND status = 'in_cleaning'", (int(r.dress_id),))
            if not cl.empty:
                st.warning(f"This dress is still at the dry cleaner (due {cl.iloc[0].due_at}). Call the cleaner or offer a substitute.")
            st.write(f"To collect now: rest of rental **{fmt(r.rental_price - r.prepayment)} KZT** + deposit **{fmt(r.deposit)} KZT**")
            if st.button("Dress given to client"):
                run("UPDATE bookings SET status='picked_up', amount_paid=rental_price WHERE booking_id=?", (int(bid),))
                st.success("Status: picked up.")
                st.rerun()
    with t2:
        # showroom clients, plus regional clients whose dress has already arrived back
        df = q("""SELECT b.booking_id, b.return_date, d.dress_id, d.code, d.name, d.category, d.deposit, c.full_name,
                         s.due_at AS back_due, s.arrived_at
                  FROM bookings b JOIN dresses d USING(dress_id) JOIN customers c USING(customer_id)
                  LEFT JOIN shipments s ON s.booking_id = b.booking_id AND s.direction = 'return'
                  WHERE b.status = 'picked_up' ORDER BY b.return_date""")
        st.write(f"Dresses with clients now: **{len(df)}**")
        if df.empty:
            return
        df["Where"] = df.apply(lambda r: "Showroom" if not isinstance(r.back_due, str)
                               else ("Arrived from region" if isinstance(r.arrived_at, str) else "Still in region"), axis=1)
        st.dataframe(df[["return_date", "code", "name", "full_name", "Where"]]
                     .rename(columns={"return_date": "Return", "code": "Code", "name": "Dress", "full_name": "Client"}),
                     hide_index=True, width="stretch")
        ready = df[df.Where != "Still in region"]
        if ready.empty:
            st.info("Regional dresses appear here after the courier brings them back (section Regional delivery).")
            return
        labels = {r.booking_id: f"{r.code} - {r.full_name} (return {r.return_date})" for r in ready.itertuples()}
        with st.form("return"):
            bid = st.selectbox("Booking", list(labels), format_func=lambda x: labels[x], key="return_booking")
            cond = st.radio("Condition", ["OK", "minor", "major"], horizontal=True)
            desc = st.text_input("Damage description (if any)")
            deduction = st.number_input("Deduction from deposit, KZT", 0, 200000, 0, step=1000)
            express = st.checkbox("Send to express cleaning (1 day, +8 000 KZT)")
            done = st.form_submit_button("Accept return and send to dry cleaning")
        if done:
            r = ready[ready.booking_id == bid].iloc[0]
            late_days = 0
            if isinstance(r.arrived_at, str):
                late_days = max(0, (date.fromisoformat(r.arrived_at) - date.fromisoformat(r.back_due)).days)
            run("UPDATE bookings SET status='returned' WHERE booking_id=?", (int(bid),))
            if cond != "OK":
                run("INSERT INTO damage_reports(booking_id, severity, description, deduction) VALUES (?,?,?,?)",
                    (int(bid), cond, desc or "Not described", int(deduction)))
            days = EXPRESS_DAYS if express else CLEANING_DAYS
            cost = (9000 if r.category == "Uzatu" else 5000) + (EXPRESS_COST if express else 0)
            due = today() + timedelta(days=days)
            run("""INSERT INTO cleaning_jobs(booking_id, dress_id, sent_at, due_at, done_at, express, cost, status)
                   VALUES (?,?,?,?, NULL, ?, ?, 'in_cleaning')""",
                (int(bid), int(r.dress_id), today().isoformat(), due.isoformat(), int(express), cost))
            fee = late_days * LATE_FEE
            st.success(f"Return accepted. Deposit to return: {fmt(r.deposit - deduction - fee)} KZT"
                       + (f" (late fee {fmt(fee)} KZT for {late_days} day(s))" if fee else "") + f". Cleaning due {due}.")


# ---------- page 3: regional delivery and returns ----------
def page_delivery():
    st.header("Regional delivery")
    t = today()
    sh = q("""SELECT s.shipment_id, s.booking_id, s.direction, s.sent_at, s.due_at, s.arrived_at, s.tracking_code,
                     s.guide_sent, s.status, z.city, z.distance_km, z.carrier, z.transit_days, z.dropoff_point,
                     d.code, d.name AS dress, c.full_name, c.phone, b.pickup_date, b.return_date, b.status AS bstatus
              FROM shipments s JOIN delivery_zones z USING(zone_id) JOIN bookings b USING(booking_id)
              JOIN dresses d ON d.dress_id = b.dress_id JOIN customers c ON c.customer_id = b.customer_id
              WHERE b.status IN ('reserved','picked_up') ORDER BY s.due_at""")
    out = sh[sh.direction == "outbound"].copy()
    back = sh[sh.direction == "return"].copy()
    if not out.empty:
        out["leave_on"] = out.apply(lambda r: (date.fromisoformat(r.due_at) - timedelta(days=int(r.transit_days))).isoformat(), axis=1)
    to_send = out[(out.status == "planned") & (out.leave_on <= (t + timedelta(days=1)).isoformat())] if not out.empty else out
    on_way = out[out.status == "in_transit"] if not out.empty else out
    if not back.empty:
        back = back[(back.status != "arrived") & (back.bstatus == "picked_up")].copy()
        back["days_late"] = back.due_at.apply(lambda x: (t - date.fromisoformat(x)).days)
    overdue = back[(back.days_late > 0) & (back.bstatus == "picked_up")] if not back.empty else back

    k = st.columns(4)
    k[0].metric("To send today / tomorrow", len(to_send))
    k[1].metric("On the way to clients", len(on_way))
    k[2].metric("Dresses in towns now", len(back))
    k[3].metric("Overdue returns", len(overdue))
    if not overdue.empty:
        st.error("Overdue: " + ", ".join(f"{r.code} from {r.city} ({r.days_late} day(s))" for r in overdue.itertuples())
                 + ". Call the client and send the return guide again.")

    t1, t2, t3 = st.tabs(["1. Send to client", "2. On the way", "3. Returns from towns"])
    with t1:
        if to_send.empty:
            st.success("Nothing to send today.")
        else:
            st.dataframe(to_send[["leave_on", "due_at", "code", "dress", "full_name", "city", "carrier"]]
                         .rename(columns={"leave_on": "Courier leaves", "due_at": "Client gets it", "code": "Code",
                                          "dress": "Dress", "full_name": "Client", "city": "Town", "carrier": "Carrier"}),
                         hide_index=True, width="stretch")
            labels = {r.shipment_id: f"{r.code} to {r.city} - {r.full_name}" for r in to_send.itertuples()}
            with st.form("send"):
                sid = st.selectbox("Shipment", list(labels), format_func=lambda x: labels[x])
                code = st.text_input("Courier tracking code", placeholder="e.g. 1234567890")
                go = st.form_submit_button("Dress handed to courier")
            if go:
                run("UPDATE shipments SET status='in_transit', sent_at=?, tracking_code=? WHERE shipment_id=?",
                    (t.isoformat(), code.strip() or None, int(sid)))
                st.success("Shipment is on the way. The client gets the tracking code on WhatsApp.")
                st.rerun()
    with t2:
        if on_way.empty:
            st.info("No dresses on the way now.")
        else:
            st.dataframe(on_way[["sent_at", "due_at", "code", "full_name", "city", "tracking_code"]]
                         .rename(columns={"sent_at": "Sent", "due_at": "Due", "code": "Code", "full_name": "Client",
                                          "city": "Town", "tracking_code": "Tracking"}), hide_index=True, width="stretch")
            labels = {r.shipment_id: f"{r.code} - {r.full_name}, {r.city}" for r in on_way.itertuples()}
            sid = st.selectbox("Delivered shipment", list(labels), format_func=lambda x: labels[x])
            if st.button("Client received the dress"):
                bid = int(on_way.set_index("shipment_id").loc[sid, "booking_id"])
                run("UPDATE shipments SET status='arrived', arrived_at=? WHERE shipment_id=?", (t.isoformat(), int(sid)))
                run("UPDATE bookings SET status='picked_up', amount_paid=rental_price WHERE booking_id=?", (bid,))
                st.success("Delivered. The return guide is in the client's WhatsApp.")
                st.rerun()
    with t3:
        if back.empty:
            st.info("No dresses in towns right now.")
            return

        def state(r):
            if r.status == "in_transit":
                return "Sent back, on the way"
            if r.days_late > 0:
                return f"OVERDUE {r.days_late} day(s)"
            return "Due today" if r.days_late == 0 else "With client"
        back["State"] = back.apply(state, axis=1)
        back["tracking_code"] = back["tracking_code"].fillna("-")
        st.dataframe(back[["due_at", "code", "full_name", "phone", "city", "tracking_code", "State"]]
                     .rename(columns={"due_at": "Back in showroom by", "code": "Code", "full_name": "Client",
                                      "phone": "Phone", "city": "Town", "tracking_code": "Return code"}),
                     hide_index=True, width="stretch")
        active = back[back.bstatus == "picked_up"]
        if active.empty:
            return
        labels = {r.shipment_id: f"{r.code} - {r.full_name}, {r.city} ({r.State})" for r in active.itertuples()}
        sid = st.selectbox("Return", list(labels), format_func=lambda x: labels[x])
        r = active.set_index("shipment_id").loc[sid]
        tracking = r.tracking_code if r.tracking_code != "-" else f"DL{int(r.booking_id):05d}R"
        zone = {"city": r.city, "transit_days": int(r.transit_days), "dropoff_point": r.dropoff_point}
        st.markdown(f'<div class="guide">{return_guide(r.full_name, r.code, r.dress, date.fromisoformat(r.return_date), zone, tracking)}</div>',
                    unsafe_allow_html=True)
        b1, b2, b3 = st.columns(3)
        if b1.button("Send return guide again"):
            run("UPDATE shipments SET guide_sent=1, tracking_code=? WHERE shipment_id=?", (tracking, int(sid)))
            st.success("Return guide sent to the client's WhatsApp.")
        if b2.button("Client handed the dress to courier"):
            run("UPDATE shipments SET status='in_transit', sent_at=?, tracking_code=? WHERE shipment_id=?",
                (t.isoformat(), tracking, int(sid)))
            st.rerun()
        if b3.button("Dress arrived in showroom"):
            run("UPDATE shipments SET status='arrived', arrived_at=?, sent_at=COALESCE(sent_at, ?) WHERE shipment_id=?",
                (t.isoformat(), t.isoformat(), int(sid)))
            st.success("Arrived. Do the condition check in Pickup and return - Returns.")
            st.rerun()


# ---------- page 4: dry cleaning ----------
def page_cleaning():
    st.header("Dry cleaning")
    df = q("""SELECT j.job_id, d.code, d.name, j.sent_at, j.due_at, j.express, j.dress_id,
                     (SELECT MIN(p.out_date) FROM rental_periods p
                       WHERE p.dress_id = j.dress_id AND p.status = 'reserved' AND p.out_date >= j.sent_at) AS next_out
              FROM cleaning_jobs j JOIN dresses d USING(dress_id)
              WHERE j.status = 'in_cleaning' ORDER BY j.due_at""")
    t = today().isoformat()

    def flag(r):
        if isinstance(r.next_out, str) and r.next_out <= r.due_at:
            return "RISK - dress must leave before cleaning is due"
        if r.due_at < t:
            return "LATE - call the cleaner"
        return "on track"
    if not df.empty:
        df["Alert"] = df.apply(flag, axis=1)
        df["next_out"] = df["next_out"].fillna("-")
    risky = df[df.Alert != "on track"] if not df.empty else df
    st.write(f"At the cleaner now: **{len(df)}**, need attention: **{len(risky)}**")
    if not risky.empty:
        st.error("Attention: " + ", ".join(f"{r.code} ({r.Alert.split(' - ')[0]})" for r in risky.itertuples()))
    if not df.empty:
        st.dataframe(df[["code", "name", "sent_at", "due_at", "express", "next_out", "Alert"]]
                     .rename(columns={"code": "Code", "name": "Dress", "sent_at": "Sent", "due_at": "Due",
                                      "express": "Express", "next_out": "Next leaves showroom"}),
                     hide_index=True, width="stretch")
        labels = {r.job_id: f"{r.code} - due {r.due_at}" for r in df.itertuples()}
        jid = st.selectbox("Cleaning finished for", list(labels), format_func=lambda x: labels[x])
        if st.button("Mark as clean and back in stock"):
            run("UPDATE cleaning_jobs SET status='done', done_at=? WHERE job_id=?", (t, int(jid)))
            st.success("Dress is back in stock.")
            st.rerun()

    st.subheader("Reservations that break the cleaning rule")
    st.caption("Old notebook reservations with 3 days or less between the dress coming back and leaving again "
               "(courier days of regional rentals included).")
    bad = q("""SELECT d.code, prev.back_date AS previous_back, nxt.out_date AS next_out,
                      COALESCE(nxt.city, prev.city, '-') AS region,
                      CAST(julianday(nxt.out_date) - julianday(prev.back_date) AS INTEGER) AS gap_days
               FROM rental_periods nxt
               JOIN rental_periods prev ON prev.dress_id = nxt.dress_id AND prev.booking_id <> nxt.booking_id
                    AND prev.status <> 'cancelled' AND prev.back_date < nxt.out_date
               JOIN dresses d ON d.dress_id = nxt.dress_id
               WHERE nxt.status = 'reserved' AND nxt.out_date >= ?
                 AND julianday(nxt.out_date) - julianday(prev.back_date) <= 3
                 AND prev.back_date = (SELECT MAX(p2.back_date) FROM rental_periods p2
                                       WHERE p2.dress_id = nxt.dress_id AND p2.status <> 'cancelled'
                                         AND p2.back_date < nxt.out_date)
               ORDER BY nxt.out_date""", (t,))
    if bad.empty:
        st.success("No conflicts.")
    else:
        st.warning(f"{len(bad)} reservation(s) need express cleaning or another dress.")
        st.dataframe(bad.rename(columns={"code": "Code", "previous_back": "Previous back", "next_out": "Next leaves",
                                         "region": "Town", "gap_days": "Days between"}),
                     hide_index=True, width="stretch")


# ---------- page 5: dashboard ----------
def kpi(col, title, value, target, good):
    status = '<span class="ok">on target</span>' if good else '<span class="bad">below target</span>'
    col.markdown(f'<div class="kpi"><div class="t">{title}</div><div class="v">{value}</div>'
                 f'<div class="g">Target {target} · {status}</div></div>', unsafe_allow_html=True)


def page_dashboard():
    st.header("Dashboard")
    months = q("SELECT DISTINCT substr(event_date,1,7) m FROM bookings WHERE event_date >= '2025-12-01' "
               "AND event_date <= date('now') ORDER BY m").m.tolist()
    c1, c2 = st.columns(2)
    m1 = c1.selectbox("From", months, index=0)
    m2 = c2.selectbox("To", months, index=max(0, len(months) - 2))
    p = (m1, m2)
    per = "substr(b.event_date,1,7) BETWEEN ? AND ?"
    start, end = m1 + "-01", q("SELECT date(? || '-01', '+1 month', '-1 day') e", (m2,)).e[0]

    revenue = q(f"SELECT COALESCE(SUM(amount_paid),0) v FROM bookings b WHERE {per}", p).v[0]
    rented = q(f"""SELECT COALESCE(SUM(julianday(return_date) - julianday(pickup_date) + 1),0) v
                   FROM bookings b WHERE {per} AND status <> 'cancelled'""", p).v[0]
    avail = q("""SELECT SUM(julianday(?) - julianday(MAX(purchase_date, ?)) + 1) v FROM dresses
                 WHERE purchase_date <= ?""", (end, start, end)).v[0]
    conflict = q(f"SELECT 100.0 * SUM(issue IS NOT NULL) / COUNT(*) v FROM bookings b WHERE {per}", p).v[0]
    on_time = q("""SELECT 100.0 * SUM(done_at <= due_at) / COUNT(*) v FROM cleaning_jobs
                   WHERE status='done' AND sent_at BETWEEN ? AND ?""", (start, end)).v[0]
    lost = q("SELECT COUNT(*) v FROM lost_requests WHERE substr(event_date,1,7) BETWEEN ? AND ?", p).v[0]
    served = q(f"SELECT COUNT(*) v FROM bookings b WHERE {per}", p).v[0]
    ret_ok = q(f"""SELECT 100.0 * SUM(s.arrived_at <= s.due_at) / COUNT(*) v FROM shipments s
                   JOIN bookings b USING(booking_id)
                   WHERE s.direction = 'return' AND s.status = 'arrived' AND {per}""", p).v[0]
    util = 100 * rented / avail
    lost_rate = 100 * lost / (lost + served)

    st.caption("Balanced scorecard: financial, customer and internal process KPIs. Targets agreed with the owner for year 1.")
    k = st.columns(3)
    n_months = months.index(m2) - months.index(m1) + 1 if m2 >= m1 else 1
    kpi(k[0], "Revenue, KZT (financial)", fmt(revenue), "2.9 mln KZT per month", revenue >= 2_900_000 * n_months)
    kpi(k[1], "Conflict rate (customer)", f"{conflict:.1f}%", "below 2%", conflict < 2)
    kpi(k[2], "Lost demand rate (customer)", f"{lost_rate:.1f}%", "below 5%", lost_rate < 5)
    st.write("")
    k = st.columns(3)
    kpi(k[0], "Dress utilization (process)", f"{util:.1f}%", "above 20%", util > 20)
    kpi(k[1], "Dry cleaning on time (process)", f"{on_time:.1f}%" if on_time is not None else "-", "above 95%",
        on_time is not None and on_time > 95)
    kpi(k[2], "Regional returns on time (process)", f"{ret_ok:.1f}%" if ret_ok is not None else "-", "above 90%",
        ret_ok is not None and ret_ok > 90)

    st.subheader("Revenue by month, KZT")
    st.bar_chart(q(f"SELECT substr(event_date,1,7) Month, SUM(amount_paid) Revenue FROM bookings b WHERE {per} GROUP BY 1",
                   p).set_index("Month"), color=PINK)
    a, b = st.columns(2)
    with a:
        st.subheader("Conflicts by month")
        st.bar_chart(q(f"""SELECT substr(event_date,1,7) Month, SUM(issue='double_booking') "Double booking",
                              SUM(issue='not_cleaned_in_time') "Not cleaned in time"
                           FROM bookings b WHERE {per} GROUP BY 1""", p).set_index("Month"),
                     color=[PINK, GREY])
    with b:
        st.subheader("Lost requests by category and size")
        lr = q("""SELECT category || ' ' || size AS Segment, COUNT(*) Requests FROM lost_requests
                  WHERE substr(event_date,1,7) BETWEEN ? AND ? GROUP BY 1 ORDER BY 2 DESC LIMIT 8""", p)
        st.bar_chart(lr.set_index("Segment"), color=PINK, horizontal=True)
    a, b = st.columns(2)
    with a:
        st.subheader("Regional rentals: on time vs late return")
        st.bar_chart(q(f"""SELECT z.city Town, SUM(s.arrived_at <= s.due_at) "On time", SUM(s.arrived_at > s.due_at) "Late"
                           FROM shipments s JOIN delivery_zones z USING(zone_id) JOIN bookings b USING(booking_id)
                           WHERE s.direction='return' AND s.status='arrived' AND {per}
                           GROUP BY 1 ORDER BY COUNT(*) DESC""", p).set_index("Town"), color=[PINK, GREY])
    with b:
        st.subheader("Revenue by channel, KZT")
        st.bar_chart(q(f"SELECT channel Channel, SUM(amount_paid) Revenue FROM bookings b WHERE {per} GROUP BY 1",
                       p).set_index("Channel"), color=PINK)
    st.subheader("Dress payback (revenue / purchase price): worst and best")
    roi = q(f"""SELECT d.code Code, d.category Category, d.size Size,
                   ROUND(100.0 * COALESCE(SUM(b.amount_paid),0) / d.purchase_price) "Payback %"
                FROM dresses d LEFT JOIN bookings b ON b.dress_id = d.dress_id AND {per}
                GROUP BY d.dress_id ORDER BY 4""", p)
    st.dataframe(pd.concat([roi.head(4), roi.tail(4)]), hide_index=True, width="stretch")

    st.subheader("Decisions supported")
    st.markdown(
        "- **Accept the booking (showroom or delivery) or offer another dress / size / date** - operational, structured "
        "(rule: dress blocked from leaving until it is back + 3 days; courier days added for towns).\n"
        "- **Which dresses to buy before the next season and which to sell** - managerial, semi-structured "
        "(lost requests by category and size, payback per dress, AI forecast).")


# ---------- page 6: AI forecast ----------
def page_forecast():
    st.header("AI demand forecast")
    st.caption("Supervised machine learning: linear regression on weekly requests (bookings + lost requests). "
               "Features: last week, 4-week average, prom season, toi season, December. Tested on the last 12 weeks.")
    from forecast import run as run_forecast
    weekly, test, results, future, coefs = run_forecast(DB_PATH)
    a, b = st.columns(2)
    with a:
        st.subheader("Accuracy on test weeks (MAPE)")
        st.dataframe(results.rename(columns={"method": "Method"}), hide_index=True, width="stretch")
    with b:
        st.subheader("Forecast, next 4 weeks")
        st.dataframe(future.rename(columns={"week_ending": "Week ending", "forecast_requests": "Requests"}),
                     hide_index=True, width="stretch")
    chart = weekly.rename(columns={"requests": "Actual"})
    chart = chart.join(test[["regression"]].rename(columns={"regression": "Regression (test)"}), how="left")
    fut = future.copy()
    fut.index = pd.to_datetime(fut["week_ending"])
    chart = pd.concat([chart, fut[["forecast_requests"]].rename(columns={"forecast_requests": "Forecast"})])
    st.line_chart(chart, color=[GREY, PINK, DARK_PINK])
    st.info(f"Expected {int(future.forecast_requests.sum())} requests in the next 4 weeks. "
            "The owner decides on extra purchases or express cleaning contracts; the model only suggests.")


def sidebar_today():
    t = today().isoformat()
    pick = q("""SELECT COUNT(*) n FROM bookings WHERE status='reserved' AND pickup_date <= ?
                AND booking_id NOT IN (SELECT booking_id FROM shipments)""", (t,)).n[0]
    send = q("""SELECT COUNT(*) n FROM shipments s JOIN delivery_zones z USING(zone_id)
                WHERE s.direction='outbound' AND s.status='planned'
                  AND date(s.due_at, '-' || z.transit_days || ' days') <= date(?, '+1 day')""", (t,)).n[0]
    late = q("""SELECT COUNT(*) n FROM shipments s JOIN bookings b USING(booking_id)
                WHERE s.direction='return' AND s.status <> 'arrived' AND b.status='picked_up' AND s.due_at < ?""", (t,)).n[0]
    clean = q("SELECT COUNT(*) n FROM cleaning_jobs WHERE status='in_cleaning' AND due_at < ?", (t,)).n[0]
    st.sidebar.markdown(f"**Today, {today().strftime('%d.%m.%Y')}**")
    st.sidebar.markdown(f"- Showroom pickups: **{pick}**\n- Courier dispatches: **{send}**\n"
                        f"- Overdue regional returns: **{late}**\n- Late dry cleaning: **{clean}**")


def main():
    st.set_page_config(page_title="DressLoop", page_icon="👗", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    if not os.path.exists(DB_PATH):
        st.error("Database not found. Run: python generate_data.py")
        return
    st.sidebar.title("DressLoop")
    st.sidebar.caption("Aru Dress - evening dress rental, Astana and nearby towns")
    pages = {
        "Availability and booking": page_booking,
        "Pickup and return": page_pickup_return,
        "Regional delivery": page_delivery,
        "Dry cleaning": page_cleaning,
        "Dashboard": page_dashboard,
        "AI forecast": page_forecast,
    }
    choice = st.sidebar.radio("Section", list(pages))
    sidebar_today()
    banner("DressLoop", "Your dress is guaranteed, clean and on time - in Astana and in nearby towns")
    pages[choice]()


if __name__ == "__main__":
    main()
