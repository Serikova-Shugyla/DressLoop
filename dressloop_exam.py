"""DressLoop final-exam add-on 1: login with 3 roles + customer web shop
(catalog, cart, test payment, order tracking, automatic promo). Same SQLite DB as the staff app."""
import os
import sqlite3
import hashlib
import uuid
from datetime import date, timedelta, datetime

import streamlit as st

import i18n
from i18n import t

import dressloop_final as fx
import ui

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dressloop.db")
BUFFER = 3                      # dry cleaning days (same rule as the staff app)
LATE_FEE = 5000
TEST_CARD = "4242424242424242"
EVENTS = ["Toi", "Uzatu", "Prom", "Corporate", "Other"]
SHOWROOM = "Pick up in the Astana showroom"
STATUS_TEXT = {"reserved": "Booked, prepaid", "picked_up": "Dress is with you",
               "returned": "Returned, in dry cleaning", "cancelled": "Cancelled"}


def con():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


def _h(p):
    return hashlib.sha256(("dressloop:" + p).encode()).hexdigest()


def migrate():
    c = con()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
        pw_hash TEXT NOT NULL, role TEXT NOT NULL, customer_id INTEGER REFERENCES customers(customer_id));
    CREATE TABLE IF NOT EXISTS payments(payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_id INTEGER REFERENCES bookings(booking_id), amount INTEGER NOT NULL, kind TEXT NOT NULL,
        method TEXT NOT NULL, status TEXT NOT NULL, tx_id TEXT, paid_at TEXT NOT NULL);""")
    if not c.execute("SELECT 1 FROM users").fetchone():
        c.execute("INSERT INTO users(username,pw_hash,role) VALUES('manager',?,'manager')", (_h("manager123"),))
        c.execute("INSERT INTO users(username,pw_hash,role) VALUES('staff',?,'staff')", (_h("staff123"),))
        phone = "+7 700 000 0000"
        row = c.execute("SELECT customer_id FROM customers WHERE phone=?", (phone,)).fetchone()
        cid = row[0] if row else c.execute(
            "INSERT INTO customers(full_name,phone,source,created_at) VALUES('Demo Client',?,'Website',?)",
            (phone, date.today().isoformat())).lastrowid
        c.execute("INSERT INTO users(username,pw_hash,role,customer_id) VALUES('client',?,'customer',?)", (_h("client123"), cid))
        top = c.execute("""SELECT customer_id FROM bookings WHERE status<>'cancelled' GROUP BY customer_id
                           ORDER BY COUNT(*) DESC LIMIT 1""").fetchone()
        if top:
            c.execute("INSERT INTO users(username,pw_hash,role,customer_id) VALUES('loyal',?,'customer',?)", (_h("loyal123"), top[0]))
    c.commit()
    c.close()


# ---------- business rules ----------
def zone_row(c, zone_id):
    return dict(c.execute("SELECT * FROM delivery_zones WHERE zone_id=?", (zone_id,)).fetchone()) if zone_id else None


def periods(event, zone):
    tday = int(zone["transit_days"]) if zone else 0
    pickup, ret = event - timedelta(1), event + timedelta(1)
    return pickup, ret, pickup - timedelta(tday), ret + timedelta(tday)


def is_free(c, dress_id, out, back):
    """Same rule as the staff app: dress blocked from leaving until back + cleaning days."""
    bk = c.execute("""SELECT 1 FROM rental_periods WHERE dress_id=? AND status IN ('reserved','picked_up','returned')
        AND out_date <= date(?, '+' || ? || ' days') AND date(back_date, '+' || ? || ' days') >= ?""",
                   (dress_id, back.isoformat(), BUFFER, BUFFER, out.isoformat())).fetchone()
    cl = c.execute("SELECT 1 FROM cleaning_jobs WHERE dress_id=? AND status='in_cleaning' AND due_at >= ?",
                   (dress_id, out.isoformat())).fetchone()
    return bk is None and cl is None


def free_dresses(c, cat, size, event, zone):
    _, _, out, back = periods(event, zone)
    rows = c.execute("SELECT * FROM dresses WHERE category=? AND size=? AND status='active' ORDER BY code", (cat, size)).fetchall()
    return [d for d in rows if is_free(c, d["dress_id"], out, back)]


def discount_for(c, cid):
    n = c.execute("SELECT COUNT(*) FROM bookings WHERE customer_id=? AND status<>'cancelled'", (cid,)).fetchone()[0]
    group = "VIP" if n >= 4 else "Repeat" if n >= 2 else "New"
    return group, (0.10 if group != "New" else 0.0)


def price(c, dress, zone, cid):
    _, disc = discount_for(c, cid)
    rent = round(dress["rental_price"] * (1 - disc))
    fee2 = 2 * int(zone["fee"]) if zone else 0          # delivery both ways, paid by the client
    return rent, fee2, rent // 2 + fee2                  # pay now = 50% prepayment + delivery


def return_guide(name, code, dress, ret, zone, tracking):
    """Return guide in the language chosen on the site."""
    return fx.guide_text(i18n.lang(), name, code, dress, ret, zone, tracking, LATE_FEE, greet=False)


def create_booking(c, item, cid):
    """Check again, then save booking + shipments + payment + stock movement in one transaction."""
    zone = zone_row(c, item["zone_id"])
    pickup, ret, out, back = periods(item["event"], zone)
    if not is_free(c, item["dress_id"], out, back):
        raise ValueError("This dress was just booked by someone else. Remove it and choose another.")
    d = c.execute("SELECT * FROM dresses WHERE dress_id=?", (item["dress_id"],)).fetchone()
    rent, fee2, pay = price(c, d, zone, cid)
    staff_id = c.execute("SELECT staff_id FROM staff WHERE role='manager' ORDER BY staff_id LIMIT 1").fetchone()[0]
    bid = c.execute("""INSERT INTO bookings(dress_id,customer_id,staff_id,created_at,event_type,event_date,pickup_date,
        return_date,channel,status,rental_price,prepayment,amount_paid) VALUES(?,?,?,?,?,?,?,?,'Website','reserved',?,?,?)""",
                    (d["dress_id"], cid, staff_id, date.today().isoformat(), item["event_type"], item["event"].isoformat(),
                     pickup.isoformat(), ret.isoformat(), rent, rent // 2, rent // 2)).lastrowid
    if zone:
        c.execute("INSERT INTO shipments(booking_id,zone_id,direction,due_at,status) VALUES(?,?,'outbound',?,'planned')",
                  (bid, zone["zone_id"], pickup.isoformat()))
        c.execute("""INSERT INTO shipments(booking_id,zone_id,direction,due_at,tracking_code,guide_sent,status)
                     VALUES(?,?,'return',?,?,1,'planned')""", (bid, zone["zone_id"], back.isoformat(), f"DL{bid:05d}R"))
        try:   # one garment bag and one return label leave the stock
            c.execute("UPDATE inventory_items SET qty=MAX(qty-1,0) WHERE name IN ('Garment bag','Return label')")
        except sqlite3.OperationalError:
            pass
    try:       # every order uses one rental tag
        c.execute("UPDATE inventory_items SET qty=MAX(qty-1,0) WHERE name='Rental tag'")
    except sqlite3.OperationalError:
        pass
    c.execute("INSERT INTO payments(booking_id,amount,kind,method,status,tx_id,paid_at) VALUES(?,?,?,?,?,?,?)",
              (bid, pay, "prepayment", "Kaspi (test)", "paid", "TEST-" + uuid.uuid4().hex[:8].upper(),
               datetime.now().isoformat(timespec="seconds")))
    return bid


# ---------- login / roles: the public landing page ----------
def _landing_data(c):
    cats = c.execute("""SELECT category, COUNT(*) n, MIN(rental_price) lo, GROUP_CONCAT(DISTINCT size) sizes,
                               (SELECT color FROM dresses d2 WHERE d2.category=d.category AND status='active'
                                GROUP BY color ORDER BY COUNT(*) DESC LIMIT 1) top_color
                        FROM dresses d WHERE status='active' GROUP BY category
                        ORDER BY CASE category WHEN 'Evening' THEN 1 WHEN 'Uzatu' THEN 2 WHEN 'Prom' THEN 3 ELSE 4 END""").fetchall()
    towns = c.execute("SELECT city, distance_km, transit_days, fee FROM delivery_zones ORDER BY distance_km").fetchall()
    dresses = c.execute("SELECT category, color FROM dresses WHERE status='active' ORDER BY dress_id").fetchall()
    clients = c.execute("SELECT COUNT(DISTINCT customer_id) FROM bookings WHERE status<>'cancelled'").fetchone()[0]
    return cats, towns, dresses, clients


CAT_TEXT = {"Evening": "Satin, sequin and velvet for a toi or a corporate party.",
            "Uzatu": "Gowns and camzol sets for the bride’s farewell evening.",
            "Prom": "Tulle, corset and A-line dresses for graduation night.",
            "National": "Embroidered and velvet dresses in Kazakh style."}
SIZE_ORDER = ["XS", "S", "M", "L", "XL"]


def _sign_in(u, p):
    c = con()
    r = c.execute("SELECT * FROM users WHERE username=? AND pw_hash=?", (u.strip(), _h(p))).fetchone()
    c.close()
    if r:
        st.session_state["user"] = dict(role=r["role"], username=r["username"], customer_id=r["customer_id"])
        return True
    return False


def signin_dialog(mode="Sign in"):
    """Opens the window with its title in the chosen language."""
    return st.dialog(t("Welcome to DressLoop"))(_signin_dialog_body)(mode)


def _signin_dialog_body(mode="Sign in"):
    choice = st.segmented_control(t("Account"), ["Sign in", "New client"], default=mode, key="auth_mode",
                                  label_visibility="collapsed", format_func=t) or "Sign in"
    if choice == "Sign in":
        with st.form("signin", border=False):
            u = st.text_input(t("Phone or username"), key="li_u")
            p = st.text_input(t("Password"), type="password", key="li_p")
            go = st.form_submit_button(t("Sign in"), type="primary", use_container_width=True)
        if go:
            if _sign_in(u, p):
                st.rerun()
            st.error(t("Wrong phone/username or password. Check the demo logins below."))
        st.caption(t("Demo: client / client123 · loyal / loyal123 · staff / staff123 · manager / manager123"))
    else:
        with st.form("signup", border=False):
            name = st.text_input(t("Full name"), key="su_n")
            phone = st.text_input(t("Phone"), key="su_ph", placeholder="+7 701 123 4567")
            pw = st.text_input(t("Password"), type="password", key="su_p")
            made = st.form_submit_button(t("Create account and start"), type="primary", use_container_width=True)
        if made:
            if not (name.strip() and phone.strip() and len(pw) >= 4):
                st.error(t("Fill in name and phone, and a password of at least 4 characters."))
            else:
                c = con()
                try:
                    row = c.execute("SELECT customer_id FROM customers WHERE phone=?", (phone.strip(),)).fetchone()
                    cid = row[0] if row else c.execute(
                        "INSERT INTO customers(full_name,phone,source,created_at) VALUES(?,?,'Website',?)",
                        (name.strip(), phone.strip(), date.today().isoformat())).lastrowid
                    c.execute("INSERT INTO users(username,pw_hash,role,customer_id) VALUES(?,?,'customer',?)",
                              (phone.strip(), _h(pw), cid))
                    c.commit()
                    st.session_state["user"] = dict(role="customer", username=phone.strip(), customer_id=cid)
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error(t("This phone already has an account. Choose Sign in."))
                finally:
                    c.close()


def gate():
    """Public landing page. Returns dict(role, username, customer_id) once signed in."""
    if "user" in st.session_state:
        return st.session_state["user"]
    c = con()
    cats, towns, dresses, clients = _landing_data(c)
    c.close()
    total = sum(r["n"] for r in cats)
    st.markdown("<style>header[data-testid='stHeader']{display:none}</style>", unsafe_allow_html=True)
    st.markdown(f"""<div class="dl-heroband"><nav aria-label="Main">{ui.logo()}
        <div class="links"><a href="#collection">{t("Collection")}</a><a href="#how">{t("How it works")}</a>
        <a href="#story">{t("Our story")}</a><a href="#delivery">{t("Delivery")}</a></div></nav>
        {ui.rail_svg(dresses)}</div>""", unsafe_allow_html=True)
    with st.container(key="landnav", horizontal=True, gap="small", vertical_alignment="center"):
        i18n.switcher("lang_land")
        nav_in = st.button(t("Sign in"), key="nav_signin", type="tertiary")
        nav_book = st.button(t("Book a dress"), key="nav_book", type="primary")
    st.markdown(f"""<div class="dl-centerhero"><p class="dl-eyebrow">{t("Aru Dress · evening dress rental · Astana")}</p>
        <h1>{t("Your dress for the evening.")} <em>{t("Booked, clean, on time.")}</em></h1>
        <p>{t("See at once which dresses are free for your date, pay half online, and get it delivered with a tracking code.")}</p>
        </div>""", unsafe_allow_html=True)
    with st.container(key="herobtns", horizontal=True, horizontal_alignment="center", gap="small"):
        hero_book = st.button(t("Book a dress"), key="hero_book", type="primary")
        hero_acc = st.button(t("Already have an account?"), key="hero_acc")
    st.markdown(f"""<div class="dl-stats center"><div><b>{total}</b><span>{t("dresses in the showroom")}</span></div>
        <div><b>{len(towns)}</b><span>{t("towns with delivery")}</span></div><div><b>{t("3 days")}</b><span>{t("cleaning between rentals")}</span></div>
        <div><b>{clients}</b><span>{t("clients served")}</span></div></div>""", unsafe_allow_html=True)
    if nav_book or hero_book:
        signin_dialog("New client")
    elif nav_in or hero_acc:
        signin_dialog("Sign in")

    cards = ""
    for i, r in enumerate(cats):
        sizes = sorted(r["sizes"].split(","), key=lambda x: SIZE_ORDER.index(x) if x in SIZE_ORDER else 9)
        cards += (f'<div class="dl-cat"><div class="art">{ui.garment_svg(r["category"], r["top_color"], f"c{i}", 150, label=t(r["category"]))}</div>'
                  f'<span class="n">{r["n"]:02d}</span><h3>{ui.esc(t(r["category"]))}</h3>'
                  f'<p>{ui.esc(t(CAT_TEXT.get(r["category"], "")))}</p><p>{t("Sizes")} {" · ".join(sizes)}</p>'
                  f'<span class="price">{t("from {0} / 3 days").format(ui.money(r["lo"]))}</span></div>')
    steps = [("Pick the date", "The catalogue shows only dresses that are free for your event, with cleaning time already counted."),
             ("Pay 50% online", "Kaspi prepayment holds the dress for you. Regular clients get −10% automatically."),
             ("Get it packed", "We pack it the day before. In Astana you pick it up; to towns a courier brings it with a tracking code."),
             ("Send it back", "The return guide and prepaid label come with the dress. Your deposit is back within a day.")]
    st_html = "".join(f'<div class="dl-step"><span class="k">{i}</span><h3>{t(head)}</h3><p>{t(body)}</p></div>'
                      for i, (head, body) in enumerate(steps, 1))
    tw = "".join(f'<div><b>{ui.esc(t(z["city"]))}</b><span>{t("same day") if z["transit_days"] == 0 else t("next day")} · '
                 f'{ui.money(z["fee"])}</span></div>' for z in towns)
    st.markdown(f"""
    <section class="dl-section" id="collection"><p class="dl-eyebrow">{t("The collection")}</p>
      <h2>{t("Four kinds of evening")}</h2><p class="sub">{t("Every dress is checked and dry-cleaned after each rental. Live availability after sign-in.")}</p>
      <div class="dl-cats">{cards}</div></section>
    <section class="dl-section" id="how"><p class="dl-eyebrow">{t("How it works")}</p>
      <h2>{t("From your date to the return")}</h2><div class="dl-steps">{st_html}</div></section>
    <section class="dl-section dl-story" id="story"><p class="dl-eyebrow">{t("Our story")}</p>
      <h2>{t("We built the service we needed ourselves")}</h2>
      <p class="sub">{t("Some of us finished school in a village. Finding a prom dress there was hard: the shops are in the city, the trip takes a day, and a rented dress could come late or not cleaned. We asked other graduates and dress rentals in Astana, and the same three problems came up every time. DressLoop is our answer.")}</p></section>
    <section class="dl-band" id="delivery"><div><p class="dl-eyebrow" style="color:#F08DB0">{t("Outside Astana too")}</p>
      <h2>{t("Delivery to {0} towns, return included").format(len(towns))}</h2>
      <p>{t("The courier brings the dress the day before your event. You hand it back the day after; the label is prepaid. Delivery is paid both ways at booking.")}</p></div><div class="dl-towns">{tw}</div></section>
    <footer class="dl-foot"><span>{ui.logo()} &nbsp;Aru Dress, Astana</span>
      <span>{t("Final exam project · company name and data are anonymised")}</span></footer>""", unsafe_allow_html=True)
    st.stop()


def logout():
    for k in ("user", "cart", "chat", "auth_mode"):
        st.session_state.pop(k, None)
    st.rerun()


def logout_button(where=None):
    if (where or st.sidebar).button(t("Log out"), key="logout"):
        logout()


# ---------- customer web shop ----------
PAGES = {}


def account_drawer(user):
    """Opens the window with its title in the chosen language."""
    return st.dialog(t("Your account"), position="right")(_account_drawer_body)(user)


def _account_drawer_body(user):
    c = con()
    if user["role"] == "customer":
        me = c.execute("SELECT full_name, phone FROM customers WHERE customer_id=?", (user["customer_id"],)).fetchone()
        group, disc = discount_for(c, user["customer_id"])
        n = c.execute("SELECT COUNT(*) FROM bookings WHERE customer_id=? AND status<>'cancelled'",
                      (user["customer_id"],)).fetchone()[0]
        st.markdown(f'<div class="dl-acct"><p class="dl-eyebrow">{t("Client")}</p><h3>{ui.esc(me["full_name"])}</h3>'
                    f'<p>{ui.esc(me["phone"])} · {t("{0} rentals").format(n)}</p><p><span class="dl-chip">{t("Group {0}").format(t(group))}</span> '
                    + (f'<span class="dl-chip rose">{t("−{0}% on every rental").format(int(disc * 100))}</span>' if disc else
                       f'<span class="dl-chip">{t("−10% after your 2nd rental")}</span>') + "</p></div>", unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="dl-acct"><p class="dl-eyebrow">{ui.esc(t(user["role"].title()))}</p>'
                    f'<h3>{ui.esc(user["username"])}</h3><p>{t("Aru Dress staff workspace")} · {date.today().strftime("%d.%m.%Y")}</p></div>',
                    unsafe_allow_html=True)
    c.close()
    st.write("")
    if st.button(t("Log out"), key="logout_drawer", type="primary", use_container_width=True):
        logout()


def _item_price(c, it, cid):
    d = c.execute("SELECT * FROM dresses WHERE dress_id=?", (it["dress_id"],)).fetchone()
    zone = zone_row(c, it["zone_id"])
    return d, zone, price(c, d, zone, cid)


def cart_drawer(user):
    """Opens the window with its title in the chosen language."""
    return st.dialog(t("Your cart"), position="right", width="medium")(_cart_drawer_body)(user)


def _cart_drawer_body(user):
    cid = user["customer_id"]
    cart = st.session_state.setdefault("cart", [])
    c = con()
    if not cart:
        st.info(t("Your cart is empty. Choose a dress in the catalogue and press Book."))
        c.close()
        return
    total = 0
    for i, it in enumerate(cart):
        d, zone, (rent, fee2, pay) = _item_price(c, it, cid)
        total += pay
        with st.container(border=True):
            a, b = st.columns([4, 1], vertical_alignment="center")
            a.markdown(f'<div class="dl-mini">{ui.garment_svg(d["category"], d["color"], f"k{i}", 84, hanger=False)}'
                       f'<div class="body"><b>{ui.esc(t(d["name"]))}</b><span>{ui.esc(d["code"])} · {t("size")} {ui.esc(d["size"])} · '
                       f'{it["event"].strftime("%d.%m.%Y")}</span><span>{ui.esc(it["town"])}</span>'
                       f'<span>{t("pay now")} <b>{ui.money(pay)}</b></span></div></div>', unsafe_allow_html=True)
            if b.button(t("Remove"), key=f"rm{i}", type="tertiary"):
                cart.pop(i)
                st.rerun(scope="fragment")
    st.markdown(f'<div class="dl-sum"><div class="t"><span>{t("To pay now (50% + delivery)")}</span><b>{ui.money(total)}</b></div></div>',
                unsafe_allow_html=True)
    with st.form("pay", border=False):
        card = st.text_input(t("Card number (test)"), placeholder="4242 4242 4242 4242")
        st.caption(t("Test mode, no real money. Any date and CVV."))
        paid = st.form_submit_button(t("Pay {0} with Kaspi (test)").format(ui.money(total)), type="primary", use_container_width=True)
    if paid:
        if card.replace(" ", "") != TEST_CARD:
            st.error(t("Test payment declined. Use the test card 4242 4242 4242 4242."))
        else:
            try:
                ids = [create_booking(c, it, cid) for it in cart]
                c.commit()
                st.session_state["cart"] = []
                st.session_state["paid"] = ids
                c.close()
                st.switch_page(PAGES["orders"])
            except ValueError as e:
                c.rollback()
                st.error(str(e))
    c.close()


def book_dialog(user, dress_id, event, zid, town):
    """Opens the window with its title in the chosen language."""
    return st.dialog(t("Book this dress"), width="large")(_book_dialog_body)(user, dress_id, event, zid, town)


def _book_dialog_body(user, dress_id, event, zid, town):
    cid = user["customer_id"]
    c = con()
    d = c.execute("SELECT * FROM dresses WHERE dress_id=?", (dress_id,)).fetchone()
    zone = zone_row(c, zid)
    rent, fee2, pay = price(c, d, zone, cid)
    group, disc = discount_for(c, cid)
    pickup, ret, out, back = periods(event, zone)
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        st.markdown(f'<div class="dl-book"><div class="art" style="background:{ui.tint(d["color"])}">'
                    f'{ui.garment_svg(d["category"], d["color"], "big", 330, label=d["name"])}</div></div>',
                    unsafe_allow_html=True)
    with right:
        st.markdown(f'<div class="dl-card"><span class="code">{ui.esc(d["code"])} · {ui.esc(t(d["category"])).upper()} · '
                    f'{t("SIZE")} {ui.esc(d["size"])}</span><span class="ttl">{ui.esc(t(d["name"]))}</span>'
                    f'<span class="meta">{ui.esc(t(str(d["color"]).capitalize()))} · {t("rented for 3 days · dry-cleaned before you get it")}</span></div>'
                    f'<div class="dl-kv"><span>{t("Event")}</span><b>{event.strftime("%d.%m.%Y")}</b>'
                    f'<span>{t("Courier brings it") if zone else t("Pick up in showroom")}</span><b>{pickup.strftime("%d.%m.%Y")}</b>'
                    f'<span>{t("Hand it back") if zone else t("Bring it back")}</span><b>{ret.strftime("%d.%m.%Y")}</b>'
                    f'<span>{t("Where")}</span><b>{ui.esc(t(town))}</b><span>{t("Deposit (at pickup, returned)")}</span><b>{ui.money(d["deposit"])}</b></div>',
                    unsafe_allow_html=True)
        etype = st.selectbox(t("Event"), EVENTS, key="bk_event", format_func=t)
        st.markdown('<div class="dl-sum">'
                    f'<div><span>{t("Rent, 3 days")}</span><span>{ui.money(rent)}'
                    + (f' <s style="opacity:.6">{ui.money(d["rental_price"])}</s>' if disc else "") + '</span></div>'
                    + (f'<div><span>{t("Promo for group {0}").format(t(group))}</span><span>−{int(disc * 100)}%</span></div>' if disc else "")
                    + (f'<div><span>{t("Delivery both ways")}</span><span>{ui.money(fee2)}</span></div>' if fee2 else "")
                    + f'<div class="t"><span>{t("Pay now: 50% of rent + delivery") if fee2 else t("Pay now: 50% of rent")}</span><b>{ui.money(pay)}</b></div></div>',
                    unsafe_allow_html=True)
        if st.button(t("Add to cart and check out"), type="primary", use_container_width=True, key="bk_add"):
            st.session_state.setdefault("cart", []).append(dict(dress_id=d["dress_id"], code=d["code"], event=event,
                                                                zone_id=zid, town=town, event_type=etype))
            st.session_state["open_cart"] = True
            c.close()
            st.rerun()
    c.close()


def catalog_page(user):
    cid = user["customer_id"]
    c = con()
    me = c.execute("SELECT full_name FROM customers WHERE customer_id=?", (cid,)).fetchone()
    group, disc = discount_for(c, cid)
    chip = f'<span class="dl-chip">{t("Client group {0}").format(t(group))}</span>'
    chip += (f' <span class="dl-chip rose">{t("−{0}% on every rental").format(int(disc * 100))}</span>' if disc else
             ' <span class="dl-chip">−10% from your 2nd rental</span>')
    st.markdown(f'<div class="dl-head"><p class="dl-eyebrow">{t("Hello, {0}").format(ui.esc(me["full_name"]))}</p>'
                f'<h2>{t("Choose your dress")}</h2><p>{chip}</p></div>', unsafe_allow_html=True)
    cats = [r[0] for r in c.execute("""SELECT category FROM dresses WHERE status='active' GROUP BY category
              ORDER BY CASE category WHEN 'Evening' THEN 1 WHEN 'Uzatu' THEN 2 WHEN 'Prom' THEN 3 ELSE 4 END""")]
    with st.container(border=True, key="filters"):
        cat = st.pills(t("Category"), cats, default=cats[0], key="f_cat", format_func=t) or cats[0]
        sizes = [s for s in SIZE_ORDER if s in {r[0] for r in c.execute(
            "SELECT DISTINCT size FROM dresses WHERE category=? AND status='active'", (cat,))}]
        a, b, d_ = st.columns([1.3, 1, 1.2])
        with a:
            size = st.segmented_control(t("Size"), sizes, default="M" if "M" in sizes else sizes[0], key="f_size") or sizes[0]
        event = b.date_input(t("Event date"), date.today() + timedelta(14), min_value=date.today() + timedelta(1), key="f_date")
        zones = {r["city"]: r["zone_id"] for r in c.execute("SELECT zone_id, city FROM delivery_zones ORDER BY distance_km")}
        town = d_.selectbox(t("Delivery"), [SHOWROOM] + list(zones), key="f_town", format_func=t)
    zid = zones.get(town)
    zone = zone_row(c, zid)
    in_cart = {i["dress_id"] for i in st.session_state.get("cart", [])}
    free = [d for d in free_dresses(c, cat, size, event, zone) if d["dress_id"] not in in_cart]
    shown, note = free, None
    if free:
        st.markdown(f'<p class="dl-eyebrow" style="margin-top:18px">{t("{0} free for {1}").format(len(free), event.strftime("%d.%m.%Y"))}</p>',
                    unsafe_allow_html=True)
    else:
        alts = [(d, why) for d, why in fx.alternatives(c, free_dresses, cat, size, event, zone, limit=6)
                if d["dress_id"] not in in_cart]
        st.warning(t("Every {0} dress in size {1} is taken for {2}.").format(cat, size, event.strftime('%d.%m.%Y'))
                   + (t(" These are free for your date:") if alts else t(" Try another date.")))
        if st.button(t("Tell the shop I need this dress"), key="lost"):
            c.execute("INSERT INTO lost_requests(request_date,event_date,category,size,channel,reason) VALUES(?,?,?,?,'Website','all_booked')",
                      (date.today().isoformat(), event.isoformat(), cat, size))
            c.commit()
            st.toast(t("Thank you. The shop sees your request and plans purchases with it."))
        shown, note = [d for d, _ in alts], {d["dress_id"]: why for d, why in alts}
    for row in range(0, len(shown), 3):
        cols = st.columns(3, gap="medium")
        for col, d in zip(cols, shown[row:row + 3]):
            rent, fee2, pay = price(c, d, zone, cid)
            with col.container(border=True, key=f"dress_{d['dress_id']}"):
                old = f"<s>{ui.money(d['rental_price'])}</s>" if rent != d["rental_price"] else ""
                why = f'<span class="meta">{ui.esc(note[d["dress_id"]])}</span>' if note else ""
                st.markdown(f'<div class="dl-card"><div class="art" style="background:{ui.tint(d["color"])}">'
                            f'{ui.garment_svg(d["category"], d["color"], d["dress_id"], 230, label=d["name"])}</div>'
                            f'<span class="code">{ui.esc(d["code"])} · {ui.esc(t(d["category"])).upper()} · {t("SIZE")} {ui.esc(d["size"])}</span>'
                            f'<span class="ttl">{ui.esc(t(d["name"]))}</span><span class="meta">{ui.esc(t(str(d["color"]).capitalize()))} · '
                            f'{t("deposit")} {ui.money(d["deposit"])}</span>{why}<div class="price"><b>{ui.money(rent)}</b>{old}</div>'
                            f'<span class="now">{t("pay now {0}").format(ui.money(pay))}{t(" incl. delivery") if fee2 else ""}</span></div>',
                            unsafe_allow_html=True)
                if st.button(t("Book"), key=f"book{d['dress_id']}", type="primary", use_container_width=True):
                    book_dialog(user, d["dress_id"], event, zid, town)
    c.close()


def orders_page(user):
    cid = user["customer_id"]
    c = con()
    st.markdown(f'<div class="dl-head"><p class="dl-eyebrow">{t("Your rentals")}</p><h2>{t("My orders")}</h2>'
                f'<p>{t("Every step of your order, live from the shop.")}</p></div>', unsafe_allow_html=True)
    if st.session_state.get("paid"):
        ids = st.session_state.pop("paid")
        st.success(t("Paid. Order ") + ", ".join(f"#{i}" for i in ids) + t(" is booked. We pack it the day before; you see each step here."))
    rows = c.execute("""SELECT b.*, d.code, d.name AS dname, d.color, d.category FROM bookings b JOIN dresses d USING(dress_id)
                        WHERE b.customer_id=? ORDER BY b.booking_id DESC LIMIT 15""", (cid,)).fetchall()
    if not rows:
        st.info(t("No orders yet. Choose a dress in Dresses."))
    for b in rows:
        with st.container(border=True):
            steps = fx.timeline(c, b)
            now = "Cancelled" if b["status"] == "cancelled" else fx.current_step(steps)
            a, z = st.columns([1, 4], vertical_alignment="center")
            a.markdown(f'<div style="display:flex;justify-content:center;background:{ui.tint(b["color"])};border-radius:16px;padding:10px 0">'
                       f'{ui.garment_svg(b["category"], b["color"], "o" + str(b["booking_id"]), 130, label=b["dname"])}</div>',
                       unsafe_allow_html=True)
            z.markdown(f'<div class="dl-card"><span class="code">{t("ORDER")} #{b["booking_id"]} · {ui.esc(b["code"])}</span>'
                       f'<span class="ttl">{ui.esc(t(b["dname"]))}</span><span class="meta">{t("Event")} {ui.esc(b["event_date"])} · '
                       f'{t("paid")} {ui.money(b["amount_paid"])} · {ui.esc(t(b["channel"]))}</span>'
                       f'<span class="meta">{t("Now")}: <b style="color:#2A1420">{ui.esc(t(now))}</b></span></div>'
                       f'{ui.timeline(steps, b["status"] == "cancelled")}', unsafe_allow_html=True)
            me = c.execute("SELECT full_name FROM customers WHERE customer_id=?", (cid,)).fetchone()
            for s in c.execute("""SELECT s.*, z.city, z.dropoff_point, z.transit_days FROM shipments s
                                  JOIN delivery_zones z USING(zone_id) WHERE s.booking_id=?""", (b["booking_id"],)):
                word = {"planned": "planned", "in_transit": "on the way", "arrived": "arrived"}[s["status"]]
                z.write(t("{0} · {1} · {2} · due {3}").format(t(s['direction'].title()), t(s['city']), t(word), s['due_at'])
                        + (t(" · tracking **{0}**").format(s['tracking_code']) if s["tracking_code"] else ""))
                if s["direction"] == "return" and b["status"] != "cancelled":
                    with z.expander(t("Return guide")):
                        st.write(return_guide(me["full_name"], b["code"], t(b["dname"]),
                                              date.fromisoformat(b["return_date"]), dict(s), s["tracking_code"]))
    c.close()


def assistant_page(user):
    st.markdown(f'<div class="dl-head"><p class="dl-eyebrow">{t("AI assistant")}</p><h2>{t("Ask about your dress")}</h2>'
                f'<p>{t("Orders, delivery, prices, sizes, deposit or return. Write in Kazakh, Russian or English.")}</p></div>',
                unsafe_allow_html=True)
    c = con()
    fx.chat_tab(c, user["customer_id"])
    c.close()


def top_actions(user, cart_count=None):
    """Right edge of the header: cart drawer (clients) and the account drawer with Log out."""
    with st.container(key="topright", horizontal=True, gap="small", vertical_alignment="center"):
        i18n.switcher("lang_top")
        cart = acct = False
        if cart_count is not None:
            cart = st.button(t("Cart · {0}").format(cart_count), key="cart_btn", type="primary" if cart_count else "secondary")
        acct = st.button(t("Account"), key="acct_btn", icon=":material/person:")
    if cart or st.session_state.pop("open_cart", False):
        cart_drawer(user)
    elif acct:
        account_drawer(user)


def customer_app(user):
    PAGES["dresses"] = st.Page(lambda: catalog_page(user), title=t("Dresses"), url_path="dresses", default=True)
    PAGES["orders"] = st.Page(lambda: orders_page(user), title=t("My orders"), url_path="orders")
    PAGES["assistant"] = st.Page(lambda: assistant_page(user), title=t("Assistant"), url_path="assistant")
    nav = st.navigation([PAGES["dresses"], PAGES["orders"], PAGES["assistant"]], position="top")
    top_actions(user, len(st.session_state.get("cart", [])))
    nav.run()