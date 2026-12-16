# DressLoop: system overview

## Look and feel
Public landing page in the style of a consumer app: a hero band with all dresses of the showroom on one rail (drawn from the database in their real colours), a centred headline with two actions and a sign-in window. Signed in, every role gets a **top navigation bar** (staff/manager: dropdown groups Orders, Operations, Clients, Insights), **Cart** and **Account / Log out** at the right edge as drawers that slide in from the right, and staff get a **Today** panel at the left edge that opens and closes. Clients book in a large booking window. Headings use **KZ Unbounded** (Regular, Black, ExtraLight), text uses **Inter**; both are self-hosted in `static/fonts` (woff2, Latin + Cyrillic incl. Kazakh) and set in `.streamlit/config.toml`. Palette: plum ink `#2A1420`, rose `#C2416E`, blush paper `#FBF6F7`. Dress cards show a fabric swatch in the dress’s real colour. Shared styles live in `ui.py`.

## What is in the system (final exam checklist)
| Exam part | Where |
|---|---|
| Core data and ERP | 15 tables in one DB: dresses, customers, bookings, suppliers, purchase_orders, inventory_items, payments, shipments, cleaning_jobs, ... A new order blocks the dress, uses stock and adds a payment; the dashboard totals change |
| Main business process with status | Orders board: Ordered → Paid → Packed → Sent / Ready → With client → Returned → Cleaned (staff move it, client sees it) |
| Supply chain | Supply chain page: low-stock alerts, reorder suggestion (rule + AI forecast), 20 suppliers with delivery days, purchase orders, receiving |
| CRM | CRM page: groups New / Repeat / VIP, order history, automatic -10% promo for Repeat and VIP, client questions from the chatbot |
| Customer screens | Login, catalog, alternatives when nothing is free, cart, test payment, order tracking, assistant; phone-friendly |
| Dashboard | Today panel (4 live numbers) + 6 KPIs with targets + charts + decisions supported |
| AI | 1) weekly demand forecast, linear regression, feeds the reorder suggestion; 2) client chatbot, TF-IDF + logistic regression intent model (8 intents, 3 languages) |
| Users and roles | customer, staff, manager, each with different screens |
| Languages | Kazakh, Russian, English on every screen (`i18n.py` + `translations.py`, 480+ phrases incl. table values); the chatbot detects the language of each question |

## Records per main table
dresses 68, customers 1 006+, bookings 1 357+, payments 1 800+, suppliers 20, inventory_items 21, purchase_orders 20+, shipments 360, cleaning_jobs 1 243, lost_requests 122, delivery_zones 10.

## Screenshots (`screenshots/`, current design; `screenshots/kk/` = every screen in Kazakh)
Public site: `landing.png`, `landing_phone.png`, `signin.png` · Client (phone): `shop_catalog_phone.png`, `book_dialog_phone.png`, `cart_drawer_phone.png`, `shop_orders_phone.png`, `assistant_phone.png`, `menu_phone.png` · Staff: `process_board.png`, `booking.png`, `booking_delivery.png`, `pickup.png`, `delivery_send.png`, `delivery_returns.png`, `cleaning.png`, `crm.png` · Manager: `supply_chain.png`, `dashboard.png`, `forecast.png`, `chatbot_model.png`, `account_drawer.png`.

## Files
`app.py` main app (staff and manager screens) · `dressloop_exam.py` login, roles, customer shop · `dressloop_ops.py` supply chain and CRM · `ui.py` design (CSS, cards, timeline) · `i18n.py` language switch · `translations.py` Kazakh and Russian texts · `dressloop_final.py` demo clock, order process board, timeline, AI chatbot, today panel · `forecast.py` AI forecast · `generate_data.py` dataset · `schema.sql` endterm tables · `schema_final.sql` tables added for the final · `queries.sql` 12 SQL queries · `diagrams/erd_final.png` ERD of all 15 tables.
