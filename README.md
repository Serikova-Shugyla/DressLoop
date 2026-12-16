# DressLoop: how to open and test

**Company:** Aru Dress, evening dress rental in Astana and nearby towns (68 dresses, owner + 2 managers).
**Why:** some of us finished school in a village, where finding a clean prom dress on time was hard. We took the real business model of an Astana dress rental (Instagram bookings, delivery to towns, dry cleaning); the company name and data are anonymised, as the brief allows. Dresses are drawn from the data instead of photos, to respect copyright.
**Languages:** the whole site works in Kazakh, Russian and English (switch **ҚАЗ / РУС / ENG** at the top right). The AI assistant answers in the language of the question.
**System:** one web app (Python + Streamlit) on **one shared SQLite database** (`dressloop.db`). ERP, process, supply chain, CRM, web shop, dashboard and AI all read and write the same tables.

## Open
- **Online:** https://dressloop-tewhh6vjh768vkdyhcjvsh.streamlit.app/ (works on a phone; if the app sleeps, press "Wake up").
- **Local:** Python 3.10+, `pip install -r requirements.txt` (Streamlit 1.68 or newer), then `streamlit run app.py`.
- `python generate_data.py` rebuilds the demo data from scratch. The extra final-exam tables are created again automatically at start.
- **Demo clock:** the demo data was simulated up to a fixed day. At start the app moves all dates forward so the data always ends **today** (table `meta`). Pickups, deliveries, overdue returns and the forecast are therefore always current.

## Test accounts
| Role | Login | Password | Sees |
|---|---|---|---|
| Customer (new client) | client | client123 | Catalog, cart, test payment, My orders (status timeline, tracking), AI Assistant |
| Customer (VIP) | loyal | loyal123 | Same, with the automatic -10% promo |
| Staff | staff | staff123 | Orders board, booking, pickup and return, regional delivery, dry cleaning, CRM |
| Manager | manager | manager123 | Everything + Supply chain, Dashboard, AI (forecast + chatbot) |

A new customer can also register with a phone number and a password.

## Test the full story (about 5 minutes)
1. **Public site** (phone or laptop): rail of all dresses at the top, *Book a dress* / *Already have an account?* open the sign-in window. Sign in as `client`.
2. **Dresses:** pick *Prom*, size *M*, an event in 2 weeks, delivery *Karaganda*. Each card shows the dress in its real colour. Press **Book** → the booking window shows dates, deposit, promo and what to pay now → **Add to cart and check out**.
3. **Cart drawer** opens on the right: card `4242 4242 4242 4242` → **Pay** → you land on **My orders** (timeline *Ordered → Paid → Packed → …*, tracking code, return guide).
   → booking, payment, dress blocked for the dates, **1 garment bag, 1 return label and 1 rental tag leave the stock**.
4. **Assistant** (top menu): "Тапсырысым қайда?" / "Как вернуть платье?" / "Where is my order?" → answers from the database, each in the language of the question. A note tells the client that questions are visible to the manager.
5. **Account** (top right) → **Log out**. Sign in as `staff`: **Orders ▾ → Process board** → the new web order is first → **Mark packed**. The **Today** panel on the left edge opens and closes.
6. Sign in as `manager`: **Insights ▾ → Supply chain** → *LOW STOCK: Garment bag* + reorder suggestion → *Create purchase order* → *Purchase orders* → *Mark received*.
7. **Insights ▾ → Dashboard:** the *Today (live)* panel shows the new order and the money; 6 KPIs with targets and *Decisions supported*.
8. **Insights ▾ → AI:** demand forecast (MAPE vs. 2 baselines) and the chatbot model.

More about the system (checklist, tables, screenshots, files): `SYSTEM_OVERVIEW.md`.
