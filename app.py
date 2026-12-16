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

from i18n import t

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "dressloop.db")

CLEANING_DAYS = 3        # standard dry cleaning: dress blocked 3 days after it is back
EXPRESS_DAYS = 1         # express cleaning: 1 day, extra cost
EXPRESS_COST = 8000
LATE_FEE = 5000          # per day, kept from the deposit if a regional return is late (TO-BE rule)
PINK, DARK_PINK, GREY = "#C2416E", "#2A1420", "#C9AEBA"   # DressLoop palette (ui.py)
CATEGORIES = ["Evening", "Uzatu", "Prom", "National"]
SIZES = ["XS", "S", "M", "L", "XL"]
CHANNELS = ["Instagram", "WhatsApp", "Walk-in", "Referral"]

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


def banner(role):
    st.markdown(f'<p class="dl-eyebrow">{t("Manager workspace") if role == "manager" else t("Staff workspace")} · '
                f'{today().strftime("%d.%m.%Y")}</p>', unsafe_allow_html=True)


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
            reason = t("Out {0} - {1}{2}, +{3} days cleaning").format(x.out_date, x.back_date, t(where.strip(" ()")).join([" (", ")"]) if where else "", buffer_days)
        elif not cl.empty:
            reason = t("In dry cleaning until {0}").format(cl.iloc[0].due_at)
        else:
            reason = ""
        rows.append({"dress_id": d.dress_id, "Code": d.code, "Dress": d.name, "Color": d.color,
                     "Price": d.rental_price, "Deposit": d.deposit,
                     "Status": "Available" if not reason else "Blocked", "Reason": reason})
    return pd.DataFrame(rows)


def return_guide(name, code, dress, ret, zone, tracking, greet=True):
    """Text the client gets on WhatsApp: how, when and where to send the dress back."""
    import i18n
    import dressloop_final as fx
    return fx.guide_text(i18n.lang(), name, code, dress, ret, zone, tracking, LATE_FEE, greet)


# ---------- page 1: availability and booking ----------
def page_booking():
    st.header(t("Availability and booking"))
    if "msg" in st.session_state:
        st.success(st.session_state.pop("msg"))
        st.markdown(f'<div class="guide">{st.session_state.pop("sms")}</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    category = c1.selectbox(t("Category"), CATEGORIES, format_func=t)
    size = c2.selectbox(t("Size"), SIZES, index=2)
    event = c3.date_input(t("Event date"), value=today() + timedelta(days=7), min_value=today())
    express = c4.checkbox(t("Express cleaning before"), help=t("Dress can leave 1 day after it is back, +8 000 KZT"))
    d1, d2 = st.columns([1, 2])
    mode = d1.radio(t("Fulfilment"), ["Showroom pickup", "Delivery to a town"], horizontal=False, format_func=t)
    zone = None
    if mode == "Delivery to a town":
        z = zones()
        city = d2.selectbox(t("Town"), z.city, format_func=lambda c: (
            lambda r: f"{c} - {r.distance_km} km, {r.carrier}, {fmt(r.fee)} KZT one way")(z.set_index('city').loc[c]))
        zone = z.set_index("city").loc[city].to_dict() | {"city": city}
    buffer_days = EXPRESS_DAYS if express else CLEANING_DAYS
    pickup, ret = event - timedelta(days=1), event + timedelta(days=1)
    transit = int(zone["transit_days"]) if zone else 0
    out_date, back_date = pickup - timedelta(days=transit), ret + timedelta(days=transit)
    if zone:
        st.caption(t("Courier leaves {0}, client gets the dress {1}, sends it back {2}, dress is in the showroom {3}. Then {4} day(s) of dry cleaning.").format(out_date, pickup, ret, back_date, buffer_days))
    else:
        st.caption(t("Pickup {0}, return {1}. A dress is blocked {2} day(s) after each return for dry cleaning.").format(pickup, ret, buffer_days))

    table = availability_table(category, size, out_date, back_date, buffer_days)
    if table.empty:
        st.warning(t("No dresses of this category and size in stock."))
        free = table
    else:
        st.dataframe(table.drop(columns=["dress_id"]), hide_index=True, width="stretch")
        free = table[table.Status == "Available"]

    if free.empty:
        st.error(t("No available dress for these dates. Record the request so the owner sees lost demand."))
        alt = []
        for s in SIZES:
            if s != size:
                tday = availability_table(category, s, out_date, back_date, buffer_days)
                if not tday.empty and (tday.Status == "Available").any():
                    alt.append(s)
        if alt:
            st.info(t("Available in other sizes: ") + ", ".join(alt))
        channel = st.selectbox(t("Request channel"), CHANNELS, key="lost_ch", format_func=t)
        if st.button(t("Record lost request")):
            run("INSERT INTO lost_requests(request_date, event_date, category, size, channel, reason) "
                "VALUES (?,?,?,?,?, 'all_booked')", (today().isoformat(), event.isoformat(), category, size, channel))
            st.success(t("Lost request saved."))
        return

    st.subheader(t("New booking"))
    labels = {r.dress_id: f"{r.Code} - {t(r.Dress)}, {t(str(r.Color).capitalize())}, {fmt(r.Price)} ₸" for r in free.itertuples()}
    with st.form("booking", clear_on_submit=True):
        dress_id = st.selectbox(t("Dress"), list(labels), format_func=lambda x: labels[x])
        f0, f00 = st.columns(2)
        phone = f0.text_input(t("Client phone"), placeholder="+7 701 123 4567")
        name = f00.text_input(t("Client name (for a new client)"))
        f1, f2, f3 = st.columns(3)
        event_type = f1.selectbox(t("Event"), ["Toi", "Uzatu", "Prom", "Corporate", "Other"], format_func=t)
        channel = f2.selectbox(t("Channel"), CHANNELS, format_func=t)
        staff = q("SELECT staff_id, full_name FROM staff")
        staff_id = f3.selectbox(t("Manager"), staff.staff_id,
                                format_func=lambda x: staff.set_index("staff_id").loc[x, "full_name"])
        prepaid = st.checkbox(t("50% prepayment received (Kaspi)") + (t(" + delivery both ways") if zone else ""))
        ok = st.form_submit_button(t("Book"))
    if not ok:
        return
    row = free[free.dress_id == dress_id].iloc[0]
    phone = phone.strip()
    if not phone:
        st.error(t("Enter the client phone."))
        return
    if not prepaid:
        st.error(t("Booking is confirmed only after 50% prepayment."))
        return
    bk, cl = blocking(dress_id, out_date, back_date, buffer_days)   # check again just before saving
    if not bk.empty or not cl.empty:
        st.error(t("This dress was just booked by another manager. Choose another dress."))
        return
    cust = q("SELECT customer_id, full_name FROM customers WHERE phone = ?", (phone,))
    import dressloop_exam as dx
    if cust.empty:
        if not name.strip():
            st.error(t("New client - enter the name."))
            return
        cid = run("INSERT INTO customers(full_name, phone, source, created_at) VALUES (?,?,?,?)",
                  (name.strip(), phone, channel, today().isoformat()))
        who = name.strip()
    else:
        cid, who = int(cust.iloc[0, 0]), cust.iloc[0, 1]
    c0 = dx.con()
    group, disc = dx.discount_for(c0, cid)                # same CRM promo as in the web shop
    c0.close()
    price = round(int(row.Price) * (1 - disc))
    bid = run("""INSERT INTO bookings(dress_id, customer_id, staff_id, created_at, event_type, event_date, pickup_date,
                 return_date, channel, status, rental_price, prepayment, amount_paid)
                 VALUES (?,?,?,?,?,?,?,?,?, 'reserved', ?, ?, ?)""",
              (int(dress_id), cid, int(staff_id), today().isoformat(), event_type, event.isoformat(),
               pickup.isoformat(), ret.isoformat(), channel, price, price // 2, price // 2))
    fee2 = 2 * int(zone["fee"]) if zone else 0
    run("""INSERT INTO payments(booking_id, amount, kind, method, status, tx_id, paid_at)
           VALUES (?,?, 'prepayment', 'Kaspi (showroom)', 'paid', ?, datetime('now','localtime'))""",
        (bid, price // 2 + fee2, f"SR-{bid}"))
    text = (f"Hello, {who}! Dress {row.Code} ({row.Dress}) is reserved for you. "
            + (f"Client group {group}: promo -{int(disc * 100)}% applied. " if disc else "")
            + f"Prepayment received: {fmt(price // 2 + fee2)} KZT. Deposit: {fmt(row.Deposit)} KZT.\n")
    if zone:
        tracking = f"DL{bid:05d}R"
        run("""INSERT INTO shipments(booking_id, zone_id, direction, due_at, status)
               VALUES (?,?, 'outbound', ?, 'planned')""", (bid, int(zone["zone_id"]), pickup.isoformat()))
        run("""INSERT INTO shipments(booking_id, zone_id, direction, due_at, tracking_code, guide_sent, status)
               VALUES (?,?, 'return', ?, ?, 1, 'planned')""",
            (bid, int(zone["zone_id"]), back_date.isoformat(), tracking))
        run("UPDATE inventory_items SET qty = MAX(qty - 1, 0) WHERE name IN ('Garment bag', 'Return label')")
    run("UPDATE inventory_items SET qty = MAX(qty - 1, 0) WHERE name = 'Rental tag'")
    if zone:
        text += (f"Delivery to {zone['city']}: you get the dress on {pickup}.\n\n"
                 + return_guide(who, row.Code, row.Dress, ret, zone, tracking, greet=False))
    else:
        text += f"Pickup in the showroom: {pickup}, return: {ret}."
    st.session_state["msg"] = f"Booked: {row.Code} for {who}" + (f", delivery to {zone['city']}." if zone else ".")
    st.session_state["sms"] = text
    st.rerun()


# ---------- page 2: showroom pickup and return ----------
def page_pickup_return():
    st.header(t("Pickup and return"))
    t1, t2 = st.tabs([t("Pickups in the showroom"), t("Returns and condition check")])
    with t1:
        df = q("""SELECT b.booking_id, b.pickup_date, d.dress_id, d.code, d.name, c.full_name, c.phone,
                         b.rental_price, b.prepayment, d.deposit
                  FROM bookings b JOIN dresses d USING(dress_id) JOIN customers c USING(customer_id)
                  WHERE b.status = 'reserved' AND b.pickup_date <= ?
                    AND b.booking_id NOT IN (SELECT booking_id FROM shipments)
                  ORDER BY b.pickup_date""", (today().isoformat(),))
        st.write(t("Dresses to give out today: **{0}**").format(len(df)))
        if not df.empty:
            st.dataframe(df[["pickup_date", "code", "name", "full_name", "phone", "rental_price", "prepayment", "deposit"]]
                         .rename(columns={"pickup_date": "Pickup", "code": "Code", "name": "Dress", "full_name": "Client",
                                          "phone": "Phone", "rental_price": "Price", "prepayment": "Prepaid",
                                          "deposit": "Deposit"}), hide_index=True, width="stretch")
            labels = {r.booking_id: f"{r.code} - {r.full_name}" for r in df.itertuples()}
            bid = st.selectbox(t("Booking"), list(labels), format_func=lambda x: labels[x], key="pickup_booking")
            r = df[df.booking_id == bid].iloc[0]
            cl = q("SELECT due_at FROM cleaning_jobs WHERE dress_id = ? AND status = 'in_cleaning'", (int(r.dress_id),))
            if not cl.empty:
                st.warning(t("This dress is still at the dry cleaner (due {0}). Call the cleaner or offer a substitute.").format(cl.iloc[0].due_at))
            st.write(t("To collect now: rest of rental **{0} KZT** + deposit **{1} KZT**").format(fmt(r.rental_price - r.prepayment), fmt(r.deposit)))
            if st.button(t("Dress given to client")):
                run("UPDATE bookings SET status='picked_up', amount_paid=rental_price, "
                    "packed_at=COALESCE(packed_at, date('now','localtime')) WHERE booking_id=?", (int(bid),))
                if r.rental_price > r.prepayment:
                    run("""INSERT INTO payments(booking_id, amount, kind, method, status, tx_id, paid_at)
                           VALUES (?,?, 'balance', 'Kaspi / cash', 'paid', ?, datetime('now','localtime'))""",
                        (int(bid), int(r.rental_price - r.prepayment), f"BAL-{int(bid)}"))
                st.success(t("Status: picked up."))
                st.rerun()
    with t2:
        # showroom clients, plus regional clients whose dress has already arrived back
        df = q("""SELECT b.booking_id, b.return_date, d.dress_id, d.code, d.name, d.category, d.deposit, c.full_name,
                         s.due_at AS back_due, s.arrived_at
                  FROM bookings b JOIN dresses d USING(dress_id) JOIN customers c USING(customer_id)
                  LEFT JOIN shipments s ON s.booking_id = b.booking_id AND s.direction = 'return'
                  WHERE b.status = 'picked_up' ORDER BY b.return_date""")
        st.write(t("Dresses with clients now: **{0}**").format(len(df)))
        if df.empty:
            return
        df["Where"] = df.apply(lambda r: "Showroom" if not isinstance(r.back_due, str)
                               else ("Arrived from region" if isinstance(r.arrived_at, str) else "Still in region"), axis=1)
        st.dataframe(df[["return_date", "code", "name", "full_name", "Where"]]
                     .rename(columns={"return_date": "Return", "code": "Code", "name": "Dress", "full_name": "Client"}),
                     hide_index=True, width="stretch")
        ready = df[df.Where != "Still in region"]
        if ready.empty:
            st.info(t("Regional dresses appear here after the courier brings them back (section Regional delivery)."))
            return
        labels = {r.booking_id: f"{r.code} - {r.full_name} (return {r.return_date})" for r in ready.itertuples()}
        with st.form("return"):
            bid = st.selectbox(t("Booking"), list(labels), format_func=lambda x: labels[x], key="return_booking")
            cond = st.radio(t("Condition"), ["OK", "minor", "major"], horizontal=True, format_func=t)
            desc = st.text_input(t("Damage description (if any)"))
            deduction = st.number_input(t("Deduction from deposit, KZT"), 0, 200000, 0, step=1000)
            express = st.checkbox(t("Send to express cleaning (1 day, +8 000 KZT)"))
            done = st.form_submit_button(t("Accept return and send to dry cleaning"))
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
            st.success(t("Return accepted. Deposit to return: {0} KZT").format(fmt(r.deposit - deduction - fee))
                       + (t(" (late fee {0} KZT for {1} day(s))").format(fmt(fee), late_days) if fee else "") + t(". Cleaning due {0}.").format(due))


# ---------- page 3: regional delivery and returns ----------
def page_delivery():
    st.header(t("Regional delivery"))
    tday = today()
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
    to_send = out[(out.status == "planned") & (out.leave_on <= (tday + timedelta(days=1)).isoformat())] if not out.empty else out
    on_way = out[out.status == "in_transit"] if not out.empty else out
    if not back.empty:
        back = back[(back.status != "arrived") & (back.bstatus == "picked_up")].copy()
        back["days_late"] = back.due_at.apply(lambda x: (tday - date.fromisoformat(x)).days)
    overdue = back[(back.days_late > 0) & (back.bstatus == "picked_up")] if not back.empty else back

    k = st.columns(4)
    k[0].metric(t("To send today / tomorrow"), len(to_send))
    k[1].metric(t("On the way to clients"), len(on_way))
    k[2].metric(t("Dresses in towns now"), len(back))
    k[3].metric(t("Overdue returns"), len(overdue))
    if not overdue.empty:
        st.error(t("Overdue: ") + ", ".join(t("{0} from {1} ({2} day(s))").format(r.code, t(r.city), r.days_late) for r in overdue.itertuples())
                 + t(". Call the client and send the return guide again."))

    t1, t2, t3 = st.tabs([t("1. Send to client"), t("2. On the way"), t("3. Returns from towns")])
    with t1:
        if to_send.empty:
            st.success(t("Nothing to send today."))
        else:
            st.dataframe(to_send[["leave_on", "due_at", "code", "dress", "full_name", "city", "carrier"]]
                         .rename(columns={"leave_on": "Courier leaves", "due_at": "Client gets it", "code": "Code",
                                          "dress": "Dress", "full_name": "Client", "city": "Town", "carrier": "Carrier"}),
                         hide_index=True, width="stretch")
            labels = {r.shipment_id: f"{r.code} → {t(r.city)} - {r.full_name}" for r in to_send.itertuples()}
            with st.form("send"):
                sid = st.selectbox(t("Shipment"), list(labels), format_func=lambda x: labels[x])
                code = st.text_input(t("Courier tracking code"), placeholder=t("e.g. 1234567890"))
                go = st.form_submit_button(t("Dress handed to courier"))
            if go:
                run("UPDATE shipments SET status='in_transit', sent_at=?, tracking_code=? WHERE shipment_id=?",
                    (tday.isoformat(), code.strip() or None, int(sid)))
                run("UPDATE bookings SET packed_at=COALESCE(packed_at, ?) WHERE booking_id=?",
                    (tday.isoformat(), int(to_send.set_index("shipment_id").loc[sid, "booking_id"])))
                st.success(t("Shipment is on the way. The client gets the tracking code on WhatsApp."))
                st.rerun()
    with t2:
        if on_way.empty:
            st.info(t("No dresses on the way now."))
        else:
            st.dataframe(on_way[["sent_at", "due_at", "code", "full_name", "city", "tracking_code"]]
                         .rename(columns={"sent_at": "Sent", "due_at": "Due", "code": "Code", "full_name": "Client",
                                          "city": "Town", "tracking_code": "Tracking"}), hide_index=True, width="stretch")
            labels = {r.shipment_id: f"{r.code} - {r.full_name}, {t(r.city)}" for r in on_way.itertuples()}
            sid = st.selectbox(t("Delivered shipment"), list(labels), format_func=lambda x: labels[x])
            if st.button(t("Client received the dress")):
                bid = int(on_way.set_index("shipment_id").loc[sid, "booking_id"])
                run("UPDATE shipments SET status='arrived', arrived_at=? WHERE shipment_id=?", (tday.isoformat(), int(sid)))
                rp = q("SELECT rental_price, amount_paid FROM bookings WHERE booking_id=?", (bid,)).iloc[0]
                run("UPDATE bookings SET status='picked_up', amount_paid=rental_price WHERE booking_id=?", (bid,))
                if rp.rental_price > rp.amount_paid:
                    run("""INSERT INTO payments(booking_id, amount, kind, method, status, tx_id, paid_at)
                           VALUES (?,?, 'balance', 'Kaspi', 'paid', ?, datetime('now','localtime'))""",
                        (bid, int(rp.rental_price - rp.amount_paid), f"BAL-{bid}"))
                st.success(t("Delivered. The return guide is in the client's WhatsApp."))
                st.rerun()
    with t3:
        if back.empty:
            st.info(t("No dresses in towns right now."))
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
        labels = {r.shipment_id: f"{r.code} - {r.full_name}, {t(r.city)} ({t(r.State)})" for r in active.itertuples()}
        sid = st.selectbox(t("Return"), list(labels), format_func=lambda x: labels[x])
        r = active.set_index("shipment_id").loc[sid]
        tracking = r.tracking_code if r.tracking_code != "-" else f"DL{int(r.booking_id):05d}R"
        zone = {"city": r.city, "transit_days": int(r.transit_days), "dropoff_point": r.dropoff_point}
        st.markdown(f'<div class="guide">{return_guide(r.full_name, r.code, r.dress, date.fromisoformat(r.return_date), zone, tracking)}</div>',
                    unsafe_allow_html=True)
        b1, b2, b3 = st.columns(3)
        if b1.button(t("Send return guide again")):
            run("UPDATE shipments SET guide_sent=1, tracking_code=? WHERE shipment_id=?", (tracking, int(sid)))
            st.success(t("Return guide sent to the client's WhatsApp."))
        if b2.button(t("Client handed the dress to courier")):
            run("UPDATE shipments SET status='in_transit', sent_at=?, tracking_code=? WHERE shipment_id=?",
                (tday.isoformat(), tracking, int(sid)))
            st.rerun()
        if b3.button(t("Dress arrived in showroom")):
            run("UPDATE shipments SET status='arrived', arrived_at=?, sent_at=COALESCE(sent_at, ?) WHERE shipment_id=?",
                (tday.isoformat(), tday.isoformat(), int(sid)))
            st.success(t("Arrived. Do the condition check in Pickup and return - Returns."))
            st.rerun()


# ---------- page 4: dry cleaning ----------
def page_cleaning():
    st.header(t("Dry cleaning"))
    df = q("""SELECT j.job_id, d.code, d.name, j.sent_at, j.due_at, j.express, j.dress_id,
                     (SELECT MIN(p.out_date) FROM rental_periods p
                       WHERE p.dress_id = j.dress_id AND p.status = 'reserved' AND p.out_date >= j.sent_at) AS next_out
              FROM cleaning_jobs j JOIN dresses d USING(dress_id)
              WHERE j.status = 'in_cleaning' ORDER BY j.due_at""")
    tday = today().isoformat()

    def flag(r):
        if isinstance(r.next_out, str) and r.next_out <= r.due_at:
            return "RISK - dress must leave before cleaning is due"
        if r.due_at < tday:
            return "LATE - call the cleaner"
        return "on track"
    if not df.empty:
        df["Alert"] = df.apply(flag, axis=1)
        df["next_out"] = df["next_out"].fillna("-")
    risky = df[df.Alert != "on track"] if not df.empty else df
    st.write(t("At the cleaner now: **{0}**, need attention: **{1}**").format(len(df), len(risky)))
    if not risky.empty:
        st.error(t("Attention: ") + ", ".join(f"{r.code} ({t(r.Alert).split(' — ')[0].split(' - ')[0]})" for r in risky.itertuples()))
    if not df.empty:
        st.dataframe(df[["code", "name", "sent_at", "due_at", "express", "next_out", "Alert"]]
                     .rename(columns={"code": "Code", "name": "Dress", "sent_at": "Sent", "due_at": "Due",
                                      "express": "Express", "next_out": "Next leaves showroom"}),
                     hide_index=True, width="stretch")
        labels = {r.job_id: f"{r.code} - {t('Due')} {r.due_at}" for r in df.itertuples()}
        jid = st.selectbox(t("Cleaning finished for"), list(labels), format_func=lambda x: labels[x])
        if st.button(t("Mark as clean and back in stock")):
            run("UPDATE cleaning_jobs SET status='done', done_at=? WHERE job_id=?", (tday, int(jid)))
            st.success(t("Dress is back in stock."))
            st.rerun()

    st.subheader(t("Reservations that break the cleaning rule"))
    st.caption(t("Old notebook reservations with 3 days or less between the dress coming back and leaving again (courier days of regional rentals included)."))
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
               ORDER BY nxt.out_date""", (tday,))
    if bad.empty:
        st.success(t("No conflicts."))
    else:
        st.warning(t("{0} reservation(s) need express cleaning or another dress.").format(len(bad)))
        st.dataframe(bad.rename(columns={"code": "Code", "previous_back": "Previous back", "next_out": "Next leaves",
                                         "region": "Town", "gap_days": "Days between"}),
                     hide_index=True, width="stretch")


# ---------- page 5: dashboard ----------
def kpi(col, title, value, target, good):
    status = f'<span class="ok">{t("on target")}</span>' if good else f'<span class="bad">{t("below target")}</span>'
    col.markdown(f'<div class="kpi"><div class="t">{title}</div><div class="v">{value}</div>'
                 f'<div class="g">{t("Target")} {target} · {status}</div></div>', unsafe_allow_html=True)


def page_dashboard():
    st.header(t("Dashboard"))
    import dressloop_final as fx
    fx.today_panel(kpi)
    first = (today().replace(day=1) - timedelta(days=365)).replace(day=1).isoformat()
    last = (today().replace(day=28) + timedelta(days=40)).replace(day=1)      # include next month (new web orders)
    months = q("SELECT DISTINCT substr(event_date,1,7) m FROM bookings WHERE event_date >= ? AND event_date < ? "
               "ORDER BY m", (first, last.isoformat())).m.tolist()
    st.subheader(t("Period (by event month)"))
    c1, c2 = st.columns(2)
    m1 = c1.selectbox(t("From"), months, index=0)
    m2 = c2.selectbox(t("To"), months, index=len(months) - 1)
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
    util = 100 * rented / avail if avail else 0
    lost_rate = 100 * lost / (lost + served) if (lost + served) else 0

    st.caption(t("Balanced scorecard: financial, customer and internal process KPIs. Targets agreed with the owner for year 1. Revenue includes kept prepayments of cancelled bookings."))
    k = st.columns(3)
    n_months = months.index(m2) - months.index(m1) + 1 if m2 >= m1 else 1
    kpi(k[0], t("Revenue, KZT (financial)"), fmt(revenue), t("2.9 mln KZT per month"), revenue >= 2_900_000 * n_months)
    kpi(k[1], t("Conflict rate (customer)"), f"{conflict:.1f}%", t("below 2%"), conflict < 2)
    kpi(k[2], t("Lost demand rate (customer)"), f"{lost_rate:.1f}%", t("below 5%"), lost_rate < 5)
    st.write("")
    k = st.columns(3)
    kpi(k[0], t("Dress utilization (process)"), f"{util:.1f}%", t("above 20%"), util > 20)
    kpi(k[1], t("Dry cleaning on time (process)"), f"{on_time:.1f}%" if on_time is not None else "-", t("above 95%"),
        on_time is not None and on_time > 95)
    kpi(k[2], t("Regional returns on time (process)"), f"{ret_ok:.1f}%" if ret_ok is not None else "-", t("above 90%"),
        ret_ok is not None and ret_ok > 90)

    st.subheader(t("Revenue by month, KZT"))
    st.bar_chart(q(f"SELECT substr(event_date,1,7) Month, SUM(amount_paid) Revenue FROM bookings b WHERE {per} GROUP BY 1",
                   p).set_index("Month"), color=PINK)
    a, b = st.columns(2)
    with a:
        st.subheader(t("Conflicts by month"))
        st.bar_chart(q(f"""SELECT substr(event_date,1,7) Month, SUM(issue='double_booking') "Double booking",
                              SUM(issue='not_cleaned_in_time') "Not cleaned in time"
                           FROM bookings b WHERE {per} GROUP BY 1""", p).set_index("Month"),
                     color=[PINK, GREY])
    with b:
        st.subheader(t("Lost requests by category and size"))
        lr = q("""SELECT category || ' ' || size AS Segment, COUNT(*) Requests FROM lost_requests
                  WHERE substr(event_date,1,7) BETWEEN ? AND ? GROUP BY 1 ORDER BY 2 DESC LIMIT 8""", p)
        st.bar_chart(lr.set_index("Segment"), color=PINK, horizontal=True)
    a, b = st.columns(2)
    with a:
        st.subheader(t("Regional rentals: on time vs late return"))
        st.bar_chart(q(f"""SELECT z.city Town, SUM(s.arrived_at <= s.due_at) "On time", SUM(s.arrived_at > s.due_at) "Late"
                           FROM shipments s JOIN delivery_zones z USING(zone_id) JOIN bookings b USING(booking_id)
                           WHERE s.direction='return' AND s.status='arrived' AND {per}
                           GROUP BY 1 ORDER BY COUNT(*) DESC""", p).set_index("Town"), color=[PINK, GREY])
    with b:
        st.subheader(t("Revenue by channel, KZT"))
        st.bar_chart(q(f"SELECT channel Channel, SUM(amount_paid) Revenue FROM bookings b WHERE {per} GROUP BY 1",
                       p).set_index("Channel"), color=PINK)
    st.subheader(t("Dress payback (revenue / purchase price): worst and best"))
    roi = q(f"""SELECT d.code Code, d.category Category, d.size Size,
                   ROUND(100.0 * COALESCE(SUM(b.amount_paid),0) / d.purchase_price) "Payback %"
                FROM dresses d LEFT JOIN bookings b ON b.dress_id = d.dress_id AND {per}
                GROUP BY d.dress_id ORDER BY 4""", p)
    st.dataframe(pd.concat([roi.head(4), roi.tail(4)]), hide_index=True, width="stretch")

    st.subheader(t("Decisions supported"))
    st.markdown(
        "- **Accept the booking (showroom or delivery) or offer another dress / size / date** - operational, structured "
        "(rule: dress blocked from leaving until it is back + 3 days; courier days added for towns).\n"
        "- **Which dresses to buy before the next season and which to sell** - managerial, semi-structured "
        "(lost requests by category and size, payback per dress, AI forecast; the reorder suggestion in Supply chain "
        "uses the same forecast).\n"
        "- **What to pack, send and reorder today** - operational, structured (Today panel above).")


# ---------- page 6: AI forecast ----------
def page_forecast():
    st.header(t("AI in DressLoop"))
    import dressloop_final as fx
    t_f, t_c = st.tabs([t("1. Demand forecast"), t("2. Client chatbot")])
    with t_c:
        fx.chatbot_admin()
    with t_f:
        forecast_body()


def forecast_body():
    st.caption(t("Supervised machine learning: linear regression on weekly requests (bookings + lost requests). Features: last week, 4-week average, prom season, toi season, December. Tested on the last 12 weeks."))
    from forecast import run as run_forecast
    weekly, test, results, future, coefs = run_forecast(DB_PATH)
    a, b = st.columns(2)
    with a:
        st.subheader(t("Accuracy on test weeks (MAPE)"))
        st.dataframe(results.rename(columns={"method": "Method"}), hide_index=True, width="stretch")
    with b:
        st.subheader(t("Forecast, next 4 weeks"))
        st.dataframe(future.rename(columns={"week_ending": "Week ending", "forecast_requests": "Requests"}),
                     hide_index=True, width="stretch")
    chart = weekly.rename(columns={"requests": "Actual"})
    chart = chart.join(test[["regression"]].rename(columns={"regression": "Regression (test)"}), how="left")
    fut = future.copy()
    fut.index = pd.to_datetime(fut["week_ending"])
    chart = pd.concat([chart, fut[["forecast_requests"]].rename(columns={"forecast_requests": "Forecast"})])
    st.line_chart(chart, color=[GREY, PINK, DARK_PINK])
    st.info(t("Expected {0} requests in the next 4 weeks. This number feeds the reorder suggestion in Supply chain (demand split by category and size vs. capacity of the dresses in stock). The owner decides on purchases; the model only suggests. The model is retrained on the last 52 weeks every time this page opens, so new orders are included.").format(int(future.forecast_requests.sum())))


def sidebar_today():
    """Left drawer (opens and closes at the edge): today's work at a glance."""
    tday = today().isoformat()
    pick = q("""SELECT COUNT(*) n FROM bookings WHERE status='reserved' AND pickup_date <= ?
                AND booking_id NOT IN (SELECT booking_id FROM shipments)""", (tday,)).n[0]
    send = q("""SELECT COUNT(*) n FROM shipments s JOIN delivery_zones z USING(zone_id)
                WHERE s.direction='outbound' AND s.status='planned'
                  AND date(s.due_at, '-' || z.transit_days || ' days') <= date(?, '+1 day')""", (tday,)).n[0]
    late = q("""SELECT COUNT(*) n FROM shipments s JOIN bookings b USING(booking_id)
                WHERE s.direction='return' AND s.status <> 'arrived' AND b.status='picked_up' AND s.due_at < ?""", (tday,)).n[0]
    clean = q("SELECT COUNT(*) n FROM cleaning_jobs WHERE status='in_cleaning' AND due_at < ?", (tday,)).n[0]
    pack = q("SELECT COUNT(*) n FROM bookings WHERE status='reserved' AND packed_at IS NULL AND prepayment > 0").n[0]
    low = q("SELECT COUNT(*) n FROM inventory_items WHERE qty <= reorder_level").n[0]
    rows = [(t("Orders to pack"), pack), (t("Showroom pickups"), pick), (t("Courier dispatches"), send),
            (t("Overdue returns"), late), (t("Late dry cleaning"), clean), (t("Stock items low"), low)]
    st.sidebar.markdown(f'<p class="dl-side">{t("Today")}</p><p class="dl-side-sub">{today().strftime("%d.%m.%Y")} · Aru Dress</p>'
                        '<div class="dl-today">'
                        + "".join(f'<div><span>{k}</span><b class="{"hot" if v else ""}">{v}</b></div>' for k, v in rows)
                        + "</div>", unsafe_allow_html=True)
    st.sidebar.caption(t("Close this panel with « at the top; open it again with » at the left edge."))


def main():
    st.set_page_config(page_title="DressLoop · Aru Dress evening dress rental", page_icon=os.path.join(BASE, "static", "favicon.png"),
                       layout="wide", initial_sidebar_state="auto")
    import ui
    import i18n
    i18n.install()                        # table and chart headers in the chosen language
    ui.inject()
    if not os.path.exists(DB_PATH):
        st.error(t("Database not found. Run: python generate_data.py"))
        return
    import dressloop_exam as dx
    import dressloop_ops as ops
    import dressloop_final as fx
    fx.roll_dates()                       # demo data always ends today
    dx.migrate()
    ops.migrate_ops()
    fx.migrate_final()
    user = dx.gate()                      # public landing page with sign-in; stops here until signed in
    logo = os.path.join(BASE, "static", "wordmark.png")
    st.logo(logo, size="large", icon_image=logo)
    if user["role"] == "customer":
        dx.customer_app(user)             # web shop for clients: Dresses, My orders, Assistant, cart drawer
        return
    P = lambda f, title, path, **kw: st.Page(f, title=title, url_path=path, **kw)
    pages = {
        t("Orders"): [P(fx.pipeline_page, t("Process board"), "board", default=True),
                      P(page_booking, t("Availability and booking"), "booking")],
        t("Operations"): [P(page_pickup_return, t("Pickup and return"), "pickup"),
                          P(page_delivery, t("Regional delivery"), "delivery"),
                          P(page_cleaning, t("Dry cleaning"), "cleaning")],
        t("Clients"): [P(ops.crm_page, "CRM", "crm")],
    }
    if user["role"] == "manager":         # manager-only screens
        pages[t("Insights")] = [P(page_dashboard, t("Dashboard"), "dashboard"), P(ops.supply_page, t("Supply chain"), "supply"),
                                P(page_forecast, "AI", "ai")]
    nav = st.navigation(pages, position="top")
    dx.top_actions(user)
    sidebar_today()
    banner(user["role"])
    nav.run()


if __name__ == "__main__":
    main()
