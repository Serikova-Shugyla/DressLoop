"""DressLoop final-exam add-on 3:
- rolling demo dates (the data always ends "today", so the demo is never out of date)
- packing step in the order process + order timeline for the client
- order pipeline board for staff (main business process with status)
- AI chatbot for clients (intent classifier, scikit-learn) that answers from the live database
- "Today" panel for the dashboard (live numbers that change during the demo)
- alternatives when no dress is free (simple recommendation)
"""
import os
import sqlite3
from datetime import date, datetime

import pandas as pd
import streamlit as st

from i18n import t

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dressloop.db")


def con():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

# ---------------------------------------------------------------- rolling demo dates
DATE_COLUMNS = {
    "customers": ["created_at"],
    "dresses": ["purchase_date"],
    "bookings": ["created_at", "event_date", "pickup_date", "return_date", "packed_at"],
    "cleaning_jobs": ["sent_at", "due_at", "done_at"],
    "lost_requests": ["request_date", "event_date"],
    "shipments": ["sent_at", "due_at", "arrived_at"],
    "purchase_orders": ["ordered_at", "expected_at", "received_at"],
}
DATETIME_COLUMNS = {"payments": ["paid_at"], "chat_log": ["asked_at"]}
SIMULATED_TODAY = "2026-12-03"     # TODAY in generate_data.py


def _cols(c, table):
    return [r[1] for r in c.execute(f"PRAGMA table_info({table})")]


def roll_dates():
    """Move every date in the database forward so that the simulated 'today' = the real today.
    Runs once a day at most; nothing happens when the data is already up to date."""
    c = con()
    c.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    row = c.execute("SELECT value FROM meta WHERE key='data_today'").fetchone()
    data_today = date.fromisoformat(row[0] if row else SIMULATED_TODAY)
    shift = (date.today() - data_today).days
    if shift > 0:
        for table, cols in DATE_COLUMNS.items():
            have = _cols(c, table)
            for col in cols:
                if col in have:
                    c.execute(f"UPDATE {table} SET {col} = date({col}, '+{shift} days') WHERE {col} IS NOT NULL")
        for table, cols in DATETIME_COLUMNS.items():
            have = _cols(c, table)
            for col in cols:
                if col in have:
                    c.execute(f"UPDATE {table} SET {col} = datetime({col}, '+{shift} days') WHERE {col} IS NOT NULL")
        old = c.execute("SELECT value FROM meta WHERE key='shift_days'").fetchone()
        c.execute("INSERT OR REPLACE INTO meta VALUES('shift_days', ?)", (str((int(old[0]) if old else 0) + shift),))
    c.execute("INSERT OR REPLACE INTO meta VALUES('data_today', ?)", (date.today().isoformat(),))
    c.commit()
    c.close()


# ---------------------------------------------------------------- extra tables / columns
CONSUMABLES = [  # name, qty, reorder level, supplier type
    ("Garment bag", 11, 10, "packaging"), ("Return label", 40, 25, "packaging"), ("Hanger", 80, 30, "packaging"),
    ("Rental tag", 120, 40, "packaging"), ("Gift box", 25, 10, "packaging"), ("Tissue paper (pack)", 18, 6, "packaging"),
    ("Dress cover (plastic)", 60, 20, "packaging"), ("Shoe bag", 22, 8, "packaging"), ("Courier envelope", 35, 15, "packaging"),
    ("Thank-you card", 90, 30, "packaging"), ("Stain remover", 9, 4, "cleaner"), ("Steamer water filter", 6, 2, "cleaner"),
    ("Lint roller", 14, 5, "cleaner"), ("Sewing kit", 7, 3, "cleaner"), ("Spare zipper", 30, 10, "cleaner"),
    ("Spare beads (bag)", 12, 4, "cleaner"), ("Fashion tape", 40, 15, "packaging"), ("Bra cups (pair)", 26, 10, "packaging"),
    ("Petticoat", 8, 3, "dress"), ("Veil", 6, 2, "dress"), ("Belt / sash", 15, 5, "dress"),
]


def migrate_final():
    c = con()
    if "packed_at" not in _cols(c, "bookings"):
        c.execute("ALTER TABLE bookings ADD COLUMN packed_at TEXT")
        # history: everything that already left the showroom was packed the day before pickup
        c.execute("""UPDATE bookings SET packed_at = date(pickup_date, '-1 day')
                     WHERE status IN ('picked_up', 'returned')
                        OR booking_id IN (SELECT booking_id FROM shipments
                                          WHERE direction='outbound' AND status <> 'planned')""")
    c.execute("""CREATE TABLE IF NOT EXISTS chat_log(chat_id INTEGER PRIMARY KEY AUTOINCREMENT,
                 customer_id INTEGER REFERENCES customers(customer_id), asked_at TEXT NOT NULL,
                 question TEXT NOT NULL, intent TEXT, confidence REAL, answered INTEGER NOT NULL)""")
    # consumables: at least 20 rows in the stock table
    if c.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0] < 20:
        for name, qty, level, kind in CONSUMABLES:
            sup = c.execute("SELECT supplier_id FROM suppliers WHERE type=? ORDER BY lead_time_days LIMIT 1",
                            (kind,)).fetchone()
            c.execute("INSERT OR IGNORE INTO inventory_items(name, qty, reorder_level, supplier_id) VALUES(?,?,?,?)",
                      (name, qty, level, sup[0]))
    # payments history: one prepayment and one balance payment per past booking (TPS record of money)
    if c.execute("SELECT COUNT(*) FROM payments").fetchone()[0] < 20:
        c.execute("""INSERT INTO payments(booking_id, amount, kind, method, status, tx_id, paid_at)
                     SELECT booking_id, prepayment, 'prepayment', 'Kaspi', 'paid', 'HIST-' || booking_id || 'P',
                            created_at || 'T12:00:00'
                     FROM bookings WHERE prepayment > 0 AND channel <> 'Website'""")
        c.execute("""INSERT INTO payments(booking_id, amount, kind, method, status, tx_id, paid_at)
                     SELECT booking_id, amount_paid - prepayment, 'balance', 'Kaspi / cash', 'paid',
                            'HIST-' || booking_id || 'B', pickup_date || 'T11:00:00'
                     FROM bookings WHERE amount_paid > prepayment AND status IN ('picked_up','returned')""")
    c.commit()
    c.close()


# ---------------------------------------------------------------- order timeline (process with status)
def timeline(c, b):
    """Steps of one order and which ones are done. b = bookings row (sqlite3.Row or dict)."""
    bid = b["booking_id"]
    out = c.execute("SELECT status FROM shipments WHERE booking_id=? AND direction='outbound'", (bid,)).fetchone()
    regional = out is not None
    clean = c.execute("SELECT status FROM cleaning_jobs WHERE booking_id=? ORDER BY job_id DESC LIMIT 1", (bid,)).fetchone()
    st_ = b["status"]
    with_client = st_ in ("picked_up", "returned")
    steps = [
        ("Ordered", True),
        ("Paid (50%)", (b["prepayment"] or 0) > 0),
        ("Packed", b["packed_at"] is not None or with_client),
        ("On the way" if regional else "Ready in showroom",
         (out is not None and out["status"] in ("in_transit", "arrived")) if regional
         else (b["packed_at"] is not None or with_client)),
        ("With you", with_client),
        ("Returned", st_ == "returned"),
        ("Cleaned", clean is not None and clean["status"] == "done"),
    ]
    return steps


def current_step(steps):
    done = [s for s, ok in steps if ok]
    return done[-1] if done else steps[0][0]


def timeline_html(steps, cancelled=False):
    if cancelled:
        return '<div style="color:#b5314c;font-weight:600">Cancelled</div>'
    parts = []
    for name, ok in steps:
        color, mark = ("#b5527a", "●") if ok else ("#c9c9c9", "○")
        parts.append(f'<span style="color:{color};white-space:nowrap">{mark} {name}</span>')
    return '<div style="line-height:1.9;font-size:0.9rem">' + ' <span style="color:#ddd">—</span> '.join(parts) + "</div>"


# ---------------------------------------------------------------- staff: order pipeline board
def pipeline_page():
    c = con()
    st.header(t("Orders: process board"))
    st.caption(t("Main business process: Ordered → Paid → Packed → Sent / Ready → With client → Returned → Cleaned. Web and showroom orders are in one list."))
    tday = date.today()
    rows = c.execute("""SELECT b.*, d.code, d.name AS dname, cu.full_name, cu.phone,
                               (SELECT z.city FROM shipments s JOIN delivery_zones z USING(zone_id)
                                WHERE s.booking_id=b.booking_id AND s.direction='outbound') AS city
                        FROM bookings b JOIN dresses d USING(dress_id) JOIN customers cu USING(customer_id)
                        WHERE b.status <> 'cancelled' AND (b.status IN ('reserved','picked_up')
                              OR b.return_date >= date(?, '-5 days'))
                        ORDER BY b.pickup_date""", (tday.isoformat(),)).fetchall()
    data = []
    for b in rows:
        steps = timeline(c, b)
        data.append(dict(id=b["booking_id"], step=current_step(steps), b=b))
    order = ["Ordered", "Paid (50%)", "Packed", "Ready in showroom", "On the way", "With you", "Returned", "Cleaned"]
    counts = {k: sum(1 for x in data if x["step"] == k) for k in order}
    cols = st.columns(4)
    cols[0].metric(t("To pack"), counts["Paid (50%)"])
    cols[1].metric(t("Packed / ready"), counts["Packed"] + counts["Ready in showroom"])
    cols[2].metric(t("On the way / with client"), counts["On the way"] + counts["With you"])
    cols[3].metric(t("Returned, cleaning"), counts["Returned"])

    st.subheader(t("To pack"))
    st.caption(t("Newest web orders first, then by pickup date. Pack at the latest the day before pickup (for towns: before the courier leaves)."))
    to_pack = [x for x in data if x["step"] == "Paid (50%)"]
    to_pack.sort(key=lambda x: (x["b"]["created_at"] != tday.isoformat(), x["b"]["pickup_date"]))
    if not to_pack:
        st.success(t("Nothing to pack."))
    else:
        st.dataframe(pd.DataFrame([{"Order": f"#{x['id']}", "Ordered": x["b"]["created_at"],
                                    "Pickup": x["b"]["pickup_date"], "Dress": x["b"]["code"],
                                    "Client": x["b"]["full_name"], "Channel": x["b"]["channel"],
                                    "Where": x["b"]["city"] or "Showroom"} for x in to_pack]),
                     hide_index=True, width="stretch")
        labels = {x["id"]: f"#{x['id']} {x['b']['code']} - {x['b']['full_name']} ({x['b']['city'] or 'showroom'})"
                  for x in to_pack}
        bid = st.selectbox(t("Order"), list(labels), format_func=lambda k: labels[k], key="pack_sel")
        if st.button(t("Mark packed")):
            c.execute("UPDATE bookings SET packed_at=? WHERE booking_id=?", (tday.isoformat(), int(bid)))
            c.commit()
            st.session_state["pack_msg"] = f"Order #{bid} packed. The client sees it in My orders."
            st.rerun()
    if "pack_msg" in st.session_state:
        st.success(st.session_state.pop("pack_msg"))

    st.subheader(t("All open orders"))
    st.dataframe(pd.DataFrame([{"Order": f"#{x['id']}", "Status": t(x["step"]), "Pickup": x["b"]["pickup_date"],
                                "Return": x["b"]["return_date"], "Dress": x["b"]["code"], "Client": x["b"]["full_name"],
                                "Channel": x["b"]["channel"], "Where": x["b"]["city"] or "Showroom"}
                               for x in data]), hide_index=True, width="stretch")
    c.close()


# ---------------------------------------------------------------- recommendation when nothing is free
def alternatives(c, free_fn, cat, size, event, zone, limit=4):
    """Other sizes of the same category, then the same size in other categories."""
    out = []
    sizes = [r[0] for r in c.execute("SELECT DISTINCT size FROM dresses WHERE category=? AND status='active'", (cat,))]
    for s in sizes:
        if s != size:
            out += [(d, t("same style, size {0}").format(s)) for d in free_fn(c, cat, s, event, zone)[:1]]
    cats = [r[0] for r in c.execute("SELECT DISTINCT category FROM dresses WHERE status='active'")]
    for k in cats:
        if k != cat:
            out += [(d, t("{0}, your size").format(t(k))) for d in free_fn(c, k, size, event, zone)[:1]]
    return out[:limit]


# ---------------------------------------------------------------- AI chatbot
TRAIN = {
    "order_status": ["тапсырысым қайда", "көйлегім қайда", "тапсырысым қай кезеңде", "заказ где", "где сейчас моё платье", "order where", "where is my order", "order status", "when will my dress arrive", "track my dress",
                     "is my dress sent", "tracking code", "has my order been packed", "where is my dress now",
                     "менің тапсырысым қайда", "тапсырыс статусы", "көйлек қашан келеді", "где мой заказ",
                     "статус заказа", "когда привезут платье", "трек номер", "my booking"],
    "return_how": ["көйлекті қалай қайтару керек", "қайтару қалай", "как сдать платье обратно", "куда вернуть", "how do i return the dress", "how to send the dress back", "return instructions",
                   "where to hand in the dress", "when should i return", "return date",
                   "көйлекті қалай қайтарамын", "қайтару", "қашан қайтару керек", "как вернуть платье",
                   "куда сдать платье", "когда возвращать", "return guide", "send it back"],
    "delivery": ["жеткізу бағасы қанша", "қалаға жеткізу", "доставка сколько стоит", "доставка в мой город", "do you deliver to karaganda", "delivery to my town", "delivery price", "how much is delivery",
                 "which cities do you deliver", "courier", "can you send to kokshetau", "shipping",
                 "жеткізу бар ма", "қарағандыға жеткізесіз бе", "доставка", "доставка в караганду",
                 "сколько стоит доставка", "deliver to temirtau"],
    "price": ["бағасы қанша", "қанша тұрады жалға алу", "сколько стоит", "есть скидка", "how much does it cost", "price of a dress", "rental price", "how much is rent", "cheap dresses",
              "do you have discounts", "promo", "discount for me", "бағасы қанша", "жеңілдік бар ма", "қанша тұрады",
              "сколько стоит аренда", "цена платья", "скидка", "price for prom dress",
              "промокод бар ма", "есть промокод", "promo code", "жеңілдік керек"],
    "deposit": ["депозит қашан қайтады", "кепіл ақы қанша", "залог сколько", "депозит вернут", "deposit", "how much is the deposit", "when do i get my deposit back", "late fee",
                "what if i damage the dress", "stain on the dress", "кепіл ақы", "депозит қашан қайтады",
                "залог", "когда вернут залог", "штраф за опоздание", "damage fee",
                "сколько стоит залог", "какой залог", "залог за платье", "депозит қанша", "кепіл қанша тұрады", "deposit amount"],
    "cancel": ["тапсырыстан бас тарту", "күнді ауыстыруға бола ма", "отменить бронь", "хочу отменить", "cancel my order", "can i cancel", "change the date", "move my booking", "refund",
               "i want to cancel", "тапсырысты болдырмау", "күнін ауыстыру", "отменить заказ",
               "перенести дату", "возврат денег", "reschedule"],
    "sizes": ["қандай өлшемдер бар", "s өлшемі бар ма", "какой размер есть", "есть размер m", "what sizes do you have", "do you have size m", "size chart", "which size should i take",
              "do you have xl", "prom dress in size s", "өлшемдер", "м өлшемі бар ма", "какие размеры есть",
              "есть ли размер s", "available sizes", "do you have uzatu dresses", "what categories"],
    "greeting": ["сәлем", "салем", "привет всем", "добрый день", "hello", "hi", "good morning", "сәлем", "сәлеметсіз бе", "привет", "здравствуйте", "hey there",
                 "thanks", "thank you", "рахмет", "спасибо"],
}
TEST = [("тапсырысым қашан келеді", "order_status"), ("көйлекті қайда тапсырамын", "return_how"), ("жеткізу бар ма", "delivery"), ("бағасы қандай", "price"), ("размеры какие", "sizes"), ("where's my dress?", "order_status"), ("track order", "order_status"), ("қайда менің көйлегім", "order_status"),
        ("how to give back the dress", "return_how"), ("как отправить платье обратно", "return_how"),
        ("do you deliver to kosshy", "delivery"), ("доставка в темиртау", "delivery"),
        ("what is the price", "price"), ("есть скидки?", "price"), ("deposit back when", "deposit"),
        ("залог вернут?", "deposit"), ("i need to cancel", "cancel"), ("перенести бронь", "cancel"),
        ("size l available?", "sizes"), ("размер xs есть", "sizes"), ("сәлем!", "greeting"), ("hi there", "greeting"),
        ("көйлекті қайтару", "return_how"), ("delivery cost to karaganda", "delivery"), ("what sizes", "sizes")]
THRESHOLD = 0.30


@st.cache_resource
def chat_model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    X = [q for k, qs in TRAIN.items() for q in qs]
    y = [k for k, qs in TRAIN.items() for _ in qs]
    model = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True),
                          LogisticRegression(max_iter=2000, C=8))
    model.fit(X, y)
    acc = sum(model.predict([q])[0] == k for q, k in TEST) / len(TEST)
    return model, round(100 * acc, 1)


def classify(q):
    model, _ = chat_model()
    proba = model.predict_proba([q])[0]
    i = proba.argmax()
    return model.classes_[i], float(proba[i])


KK_LETTERS = set("әғқңөұүһіӘҒҚҢӨҰҮҺІ")
KK_WORDS = {"тапсырыс", "тапсырысым", "көйлек", "көйлекті", "қайда", "қалай", "қашан", "қанша", "керек", "бар", "жоқ",
            "ма", "ме", "ба", "бе", "па", "пе", "менің", "сәлем", "рахмет", "жеткізу", "бағасы", "өлшем", "кепіл"}


def detect_lang(q, fallback="en"):
    """Language of the question: Kazakh letters or words -> kk, other Cyrillic -> ru, Latin -> en."""
    if any(ch in KK_LETTERS for ch in q):
        return "kk"
    words = {w.strip("?!.,") for w in q.lower().split()}
    if any("а" <= ch <= "я" or ch in "ёЁ" or "А" <= ch <= "Я" for ch in q):
        return "kk" if words & KK_WORDS else "ru"
    if any(ch.isalpha() for ch in q):
        return "en"
    return fallback


GUIDE = dict(
    en=dict(hello="Hello, {name}! ", head="Return guide for dress {code} ({dress}).",
            when="1. When: {d}, the day after your event.", how="2. How: {how}",
            courier="Our courier comes to your address in {city} on {d} between 10:00 and 14:00.",
            point="Hand the dress in at the {point} on {d} before 18:00.",
            track="3. Tracking code: {tr}. Return delivery is already paid.",
            pack="4. Pack the dress in our garment bag with all accessories. Do not wash or iron it.",
            dep="5. Deposit comes back to your Kaspi within 1 day after we check the dress. Each day of delay costs {fee} KZT from the deposit.",
            q="Questions: write to us on WhatsApp."),
    kk=dict(hello="Сәлеметсіз бе, {name}! ", head="{code} көйлегін ({dress}) қайтару нұсқаулығы.",
            when="1. Қашан: {d}, іс-шарадан кейінгі күні.", how="2. Қалай: {how}",
            courier="Курьеріміз {d} күні 10:00–14:00 аралығында {city} қаласындағы мекенжайыңызға келеді.",
            point="Көйлекті {d} күні 18:00-ге дейін {point} тапсырыңыз.",
            track="3. Трек-код: {tr}. Қайтару жеткізуі төленген.",
            pack="4. Көйлекті барлық аксессуарларымен біздің қапқа салыңыз. Жумаңыз және үтіктемеңіз.",
            dep="5. Көйлекті тексергеннен кейін 1 күн ішінде депозит Kaspi-ге қайтады. Әр кешіккен күн үшін депозиттен {fee} ₸ ұсталады.",
            q="Сұрақтар болса, WhatsApp-қа жазыңыз."),
    ru=dict(hello="Здравствуйте, {name}! ", head="Инструкция по возврату платья {code} ({dress}).",
            when="1. Когда: {d}, на следующий день после мероприятия.", how="2. Как: {how}",
            courier="Наш курьер приедет по вашему адресу в {city} {d} с 10:00 до 14:00.",
            point="Сдайте платье в {point} {d} до 18:00.",
            track="3. Трек-номер: {tr}. Обратная доставка уже оплачена.",
            pack="4. Упакуйте платье в наш чехол со всеми аксессуарами. Не стирайте и не гладьте его.",
            dep="5. Залог вернётся на Kaspi в течение 1 дня после проверки платья. За каждый день опоздания из залога удерживается {fee} ₸.",
            q="Вопросы: пишите нам в WhatsApp."),
)


def guide_text(lg, name, code, dress, ret, zone, tracking, late_fee, greet=True):
    """Return guide for the client, in the given language."""
    g = GUIDE.get(lg, GUIDE["en"])
    d = ret.strftime("%d.%m.%Y")
    how = (g["courier"].format(city=tr(lg, zone["city"]), d=d) if zone["transit_days"] == 0
           else g["point"].format(point=tr_point(lg, zone["dropoff_point"]), d=d))
    lines = [(g["hello"].format(name=name) if greet else "") + g["head"].format(code=code, dress=dress),
             g["when"].format(d=d), g["how"].format(how=how), g["track"].format(tr=tracking), g["pack"],
             g["dep"].format(fee=f"{late_fee:,}".replace(",", " ")), g["q"]]
    return "\n".join(lines)


def tr_point(lg, text):
    """'CDEK pickup point, Town' in the language of the question."""
    head = "CDEK pickup point, "
    if text.startswith(head):
        town = tr(lg, text[len(head):])
        return {"kk": f"CDEK пункті, {town}", "ru": f"пункт CDEK, {town}"}.get(lg, text)
    return tr(lg, text)


def tr(lg, text):
    """Translate a fixed phrase into the language of the question (not of the screen)."""
    from translations import KK, RU
    return {"kk": KK, "ru": RU}.get(lg, {}).get(text, text)


ANSWERS = {
    "no_orders": dict(en="You have no orders yet. Choose a dress in Dresses.",
                      kk="Сізде әзірге тапсырыс жоқ. Dresses бетінен көйлек таңдаңыз.",
                      ru="У вас пока нет заказов. Выберите платье в разделе Dresses."),
    "status": dict(en="Order #{id} ({code} {name}, event {event}): **{step}**. Pickup / delivery date: {pickup}.",
                   kk="#{id} тапсырыс ({code} {name}, іс-шара {event}): **{step}**. Алу / жеткізу күні: {pickup}.",
                   ru="Заказ #{id} ({code} {name}, мероприятие {event}): **{step}**. Дата получения / доставки: {pickup}."),
    "tracking": dict(en=" Tracking code: {code}.", kk=" Трек-код: {code}.", ru=" Трек-номер: {code}."),
    "return_none": dict(en="After the event you bring the dress back the next day. Your order will show the exact date.",
                        kk="Іс-шарадан кейінгі күні көйлекті қайтарасыз. Нақты күні тапсырысыңызда көрсетіледі.",
                        ru="Платье возвращается на следующий день после мероприятия. Точная дата видна в заказе."),
    "return_showroom": dict(en="Bring dress {code} back to the Astana showroom on {date}. Do not wash or iron it.",
                            kk="{code} көйлегін {date} күні Астанадағы шоурумға әкеліңіз. Жумаңыз және үтіктемеңіз.",
                            ru="Верните платье {code} в шоурум в Астане {date}. Не стирайте и не гладьте его."),
    "return_courier": dict(en="our courier picks it up at your address 10:00-14:00",
                           kk="курьер мекенжайыңыздан 10:00-14:00 аралығында алып кетеді",
                           ru="курьер заберёт его по вашему адресу с 10:00 до 14:00"),
    "return_point": dict(en="hand it in at the {point} before 18:00", kk="{point} пунктіне 18:00-ге дейін тапсырыңыз",
                         ru="сдайте его в пункт {point} до 18:00"),
    "return_town": dict(en="Return of {code}: on {date} {how}. Return delivery is already paid. Pack it in our garment bag; each late day costs 5 000 KZT from the deposit.",
                        kk="{code} қайтару: {date} күні {how}. Қайтару жеткізуі төленген. Біздің қапқа салыңыз; әр кешіккен күн депозиттен 5 000 ₸.",
                        ru="Возврат {code}: {date} {how}. Обратная доставка уже оплачена. Упакуйте платье в наш чехол; каждый день опоздания — 5 000 ₸ из залога."),
    "delivery": dict(en="We deliver to {n} towns near Astana (price one way): {list}. The client pays delivery both ways.",
                     kk="Астана маңындағы {n} қалаға жеткіземіз (бір жаққа бағасы): {list}. Жеткізу екі жаққа да төленеді.",
                     ru="Доставляем в {n} городов рядом с Астаной (цена в одну сторону): {list}. Доставка оплачивается в обе стороны."),
    "price": dict(en="Rental for 3 days: {list}. You pay 50% now. Your client group is **{group}**",
                  kk="3 күнге жалға алу: {list}. Қазір 50% төлейсіз. Сіздің клиент тобыңыз: **{group}**",
                  ru="Аренда на 3 дня: {list}. Сейчас оплачиваете 50%. Ваша группа клиента: **{group}**"),
    "promo_yes": dict(en=", so you get **-{d}%** automatically.", kk=", сондықтан **-{d}%** жеңілдік автоматты түрде беріледі.",
                      ru=", поэтому скидка **-{d}%** применяется автоматически."),
    "promo_no": dict(en=". After 2 rentals you get -10% automatically.", kk=". 2 рет жалға алғаннан кейін -10% автоматты түрде беріледі.",
                     ru=". После 2 аренд скидка -10% применяется автоматически."),
    "deposit": dict(en="The deposit is paid at pickup and comes back to your Kaspi within 1 day after we check the dress. Small damage is deducted from it; a late return costs 5 000 KZT per day.",
                    kk="Депозит көйлекті алғанда төленеді және тексергеннен кейін 1 күн ішінде Kaspi-ге қайтарылады. Шағын зақым одан шегеріледі; кешіккен әр күн — 5 000 ₸.",
                    ru="Залог вносится при получении и возвращается на Kaspi в течение 1 дня после проверки платья. Мелкие повреждения вычитаются из него; каждый день опоздания — 5 000 ₸."),
    "cancel": dict(en="You can move the date for free if another dress or date is free - write to us on WhatsApp. If you cancel, the 50% prepayment is kept, because the dress was blocked for you.",
                   kk="Басқа көйлек немесе күн бос болса, күнді тегін ауыстыруға болады — WhatsApp-қа жазыңыз. Бас тартсаңыз, 50% алдын ала төлем қайтарылмайды, себебі көйлек сізге бұғатталған еді.",
                   ru="Дату можно бесплатно перенести, если свободно другое платье или дата — напишите нам в WhatsApp. При отмене предоплата 50% не возвращается, так как платье было забронировано для вас."),
    "sizes": dict(en="Our stock: {list}. Dresses shows which ones are free for your date.",
                  kk="Біздегі көйлектер: {list}. Dresses беті күніңізге қайсысы бос екенін көрсетеді.",
                  ru="Наши платья: {list}. Раздел Dresses показывает, какие свободны на вашу дату."),
    "stock_item": dict(en="{cat} ({n} dresses, sizes {s})", kk="{cat} ({n} көйлек, өлшемдері {s})", ru="{cat} ({n} платьев, размеры {s})"),
    "greeting": dict(en="Hello! Ask me about your order, delivery, prices, sizes, the deposit or how to return the dress.",
                     kk="Сәлеметсіз бе! Тапсырыс, жеткізу, баға, өлшем, депозит немесе көйлекті қайтару туралы сұраңыз.",
                     ru="Здравствуйте! Спросите о заказе, доставке, ценах, размерах, залоге или возврате платья."),
    "unsure": dict(en="I am not sure I understood. I passed your question to a manager, they will answer on WhatsApp.",
                   kk="Сұрағыңызды толық түсінбедім. Оны менеджерге жібердім, ол WhatsApp арқылы жауап береді.",
                   ru="Я не совсем понял вопрос. Я передал его менеджеру, он ответит в WhatsApp."),
}


def say(key, lg, **kw):
    return ANSWERS[key].get(lg, ANSWERS[key]["en"]).format(**kw)


def answer(c, cid, intent, lg="en"):
    from dressloop_exam import discount_for
    last = c.execute("""SELECT b.*, d.code, d.name AS dname FROM bookings b JOIN dresses d USING(dress_id)
                        WHERE b.customer_id=? AND b.status<>'cancelled' ORDER BY b.booking_id DESC LIMIT 1""",
                     (cid,)).fetchone()
    if intent == "order_status":
        if not last:
            return say("no_orders", lg)
        steps = timeline(c, last)
        tr_ = c.execute("SELECT tracking_code FROM shipments WHERE booking_id=? AND tracking_code IS NOT NULL "
                        "ORDER BY direction='outbound' DESC LIMIT 1", (last["booking_id"],)).fetchone()
        return (say("status", lg, id=last["booking_id"], code=last["code"], name=tr(lg, last["dname"]), event=last["event_date"],
                    step=tr(lg, current_step(steps)), pickup=last["pickup_date"])
                + (say("tracking", lg, code=tr_[0]) if tr_ else ""))
    if intent == "return_how":
        if not last:
            return say("return_none", lg)
        z = c.execute("""SELECT z.* FROM shipments s JOIN delivery_zones z USING(zone_id)
                         WHERE s.booking_id=? AND s.direction='return'""", (last["booking_id"],)).fetchone()
        if not z:
            return say("return_showroom", lg, code=last["code"], date=last["return_date"])
        how = say("return_courier", lg) if z["transit_days"] == 0 else say("return_point", lg, point=tr_point(lg, z["dropoff_point"]))
        return say("return_town", lg, code=last["code"], date=last["return_date"], how=how)
    if intent == "delivery":
        z = c.execute("SELECT city, fee, transit_days FROM delivery_zones ORDER BY distance_km").fetchall()
        lst = ", ".join(f"{tr(lg, r['city'])} {r['fee']:,} ₸".replace(",", " ") for r in z)
        return say("delivery", lg, n=len(z), list=lst)
    if intent == "price":
        rows = c.execute("SELECT category, MIN(rental_price) lo, MAX(rental_price) hi FROM dresses "
                         "WHERE status='active' GROUP BY 1").fetchall()
        group, disc = discount_for(c, cid)
        lst = "; ".join(f"{tr(lg, r['category'])} {r['lo']:,}-{r['hi']:,} ₸".replace(",", " ") for r in rows)
        return (say("price", lg, list=lst, group=tr(lg, group))
                + (say("promo_yes", lg, d=int(disc * 100)) if disc else say("promo_no", lg)))
    if intent == "deposit":
        return say("deposit", lg)
    if intent == "cancel":
        return say("cancel", lg)
    if intent == "sizes":
        rows = c.execute("SELECT category, GROUP_CONCAT(DISTINCT size) s, COUNT(*) n FROM dresses "
                         "WHERE status='active' GROUP BY 1").fetchall()
        lst = "; ".join(say("stock_item", lg, cat=tr(lg, r["category"]), n=r["n"], s=r["s"]) for r in rows)
        return say("sizes", lg, list=lst)
    return say("greeting", lg)


def chat_tab(c, cid):
    import i18n
    st.markdown(f'<div class="dl-note" role="note"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">'
                f'<path d="M12 4.5C7 4.5 2.7 7.6 1 12c1.7 4.4 6 7.5 11 7.5s9.3-3.1 11-7.5c-1.7-4.4-6-7.5-11-7.5zm0 12.5a5 5 0 110-10 '
                f'5 5 0 010 10zm0-8a3 3 0 100 6 3 3 0 000-6z" fill="currentColor"/></svg>'
                f'<span>{t("Your questions are saved and visible to the shop manager, so they can answer what the assistant cannot.")}</span></div>',
                unsafe_allow_html=True)
    hist = st.session_state.setdefault("chat", [])
    for role, text in hist[-8:]:
        with st.chat_message(role, avatar=":material/checkroom:" if role == "assistant" else ":material/person:"):
            st.markdown(text)
    q = st.chat_input(t("Ask a question, e.g. Where is my order?"))
    if q:
        lg = detect_lang(q, i18n.lang())
        intent, p = classify(q)
        ok = p >= THRESHOLD
        reply = answer(c, cid, intent, lg) if ok else say("unsure", lg)
        c.execute("INSERT INTO chat_log(customer_id, asked_at, question, intent, confidence, answered) VALUES(?,?,?,?,?,?)",
                  (cid, datetime.now().isoformat(timespec="seconds"), q, intent, round(p, 2), int(ok)))
        c.commit()
        hist += [("user", q), ("assistant", reply)]
        st.rerun()


def chatbot_admin():
    """Manager view of the chatbot model: accuracy and questions that need a human."""
    _, acc = chat_model()
    c = con()
    n = c.execute("SELECT COUNT(*), COALESCE(SUM(answered),0) FROM chat_log").fetchone()
    k = st.columns(3)
    k[0].metric(t("Intent accuracy on test phrases"), f"{acc}%")
    k[1].metric(t("Questions asked"), n[0])
    k[2].metric(t("Passed to a manager"), n[0] - n[1])
    st.caption(t("Model: TF-IDF of character n-grams + logistic regression, {0} training phrases in 3 languages, {1} separate test phrases, 8 intents. If the model is less than {2}% sure, the question goes to a human (human in the loop).").format(sum(len(v) for v in TRAIN.values()), len(TEST), int(THRESHOLD * 100)))
    log = pd.read_sql_query("""SELECT l.asked_at AS Time, cu.full_name AS Client, l.question AS Question,
                                      l.intent AS Intent, l.confidence AS Confidence,
                                      CASE l.answered WHEN 1 THEN 'bot' ELSE 'MANAGER' END AS "Answered by"
                               FROM chat_log l LEFT JOIN customers cu USING(customer_id)
                               ORDER BY l.chat_id DESC LIMIT 30""", c)
    if log.empty:
        st.info(t("No questions yet. Log in as a client and open the Assistant tab."))
    else:
        st.dataframe(log, hide_index=True, width="stretch")
    c.close()


# ---------------------------------------------------------------- dashboard: live "today" panel
def today_panel(kpi):
    c = con()
    tday = date.today().isoformat()
    orders = c.execute("SELECT COUNT(*) FROM bookings WHERE created_at=? AND status<>'cancelled'", (tday,)).fetchone()[0]
    money = c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE substr(paid_at,1,10)=? AND status='paid'",
                      (tday,)).fetchone()[0]
    low = c.execute("SELECT COUNT(*) FROM inventory_items WHERE qty<=reorder_level").fetchone()[0]
    out = c.execute("SELECT COUNT(*) FROM bookings WHERE status='picked_up'").fetchone()[0]
    c.close()
    st.subheader(t("Today, {0} (live)").format(date.today().strftime('%d.%m.%Y')))
    k = st.columns(4)
    kpi(k[0], t("New orders today"), str(orders), t("every order counts"), True)
    kpi(k[1], t("Money received today, KZT"), f"{int(money):,}".replace(",", " "), t("prepayments + balances"), True)
    kpi(k[2], t("Stock items below reorder level"), str(low), "0", low == 0)
    kpi(k[3], t("Dresses with clients now"), str(out), t("track returns"), True)
    st.caption(t("Decision this supports: what to pack, reorder and follow up today (operational, structured)."))
    st.write("")
