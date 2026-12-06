# Autonomous WhatsApp AI Agent for E-Commerce

CodeMZ Internships — **AI Agents Development with Python**, capstone
**SPEC-CAPSTONE-2026**, graded out of **100 points**.

A WhatsApp AI agent (Gemini 2.5 + Neonize) that serves the customers of a
FastAPI + SQLite e-commerce store: it understands Arabic and English,
manages carts, finishes orders and tracks shipments — using only real
backend calls. **Zero Hallucination:** it never invents a price or a stock
number.

## Repository

**https://github.com/osmanosama227-glitch/ecommerce-whatsapp-agent** — public,
pushed Dec 6, 2026, commit `13c00c4` (all 17 files, no `.env` or database
files on the remote).

## Project layout

```
ecommerce-whatsapp-agent/
├── backend/            # starter FastAPI backend (from the CodeMZ Drive link)
│   ├── main.py, models.py, database.py, schemas.py, seed_data.py
├── tools.py            # the 10 mandatory tools (Type Hints + Docstrings)
├── agent.py            # Gemini 2.5 brain, per-phone sessions, multi-tool loop
├── simulate_chat.py    # terminal simulator (test chat + tools without a phone)
├── bot.py              # live WhatsApp via Neonize (QR or pair-code login)
├── test_bot.py         # 23 unit checks for the bot's message handling
├── requirements.txt
├── .env.example        # copy to .env, fill in GEMINI_API_KEY, never commit .env
└── README.md
```

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env        # then put your Gemini key in .env

# 1. Backend (terminal 1)
cd backend
python seed_data.py         # 3 categories, 7 products
uvicorn main:app --reload   # http://127.0.0.1:8000

# 2. Test the tools without a Gemini key (terminal 2, project root)
python simulate_chat.py --demo

# 3. Chat with the real agent (needs GEMINI_API_KEY in .env)
python simulate_chat.py

# 4. Live WhatsApp bot (terminal 2, project root; backend still running)
python bot.py               # scan the QR code with WhatsApp
python bot.py --pair-phone 201000000000   # ...or pair with an 8-digit code
# First run prints a QR code (also saved as whatsapp-qr.txt) — scan it in
# WhatsApp: Linked devices -> Link a device. The session is saved in
# whatsapp-session.db, so later runs resume without a QR.
# Prefer a secondary/test number: Neonize is an unofficial WhatsApp client
# and WhatsApp can limit numbers that use one.
```

## The 10 tools (`tools.py`)

| # | Tool | Endpoint |
|---|---|---|
| 01 | `list_categories()` | GET /categories |
| 02 | `search_products(keyword, category_id, in_stock_only)` | GET /products |
| 03 | `get_product_details(product_id)` | GET /products/{id} |
| 04 | `get_customer_cart(customer_name)` | GET /cart/{name} |
| 05 | `add_item_to_cart(customer_name, product_id, quantity=1)` | POST /cart/items |
| 06 | `remove_cart_item(item_id)` | DELETE /cart/items/{id} |
| 07 | `clear_customer_cart(customer_name)` | DELETE /cart/{name} |
| 08 | `checkout_cart(customer_name, shipping_address)` | POST /orders/checkout |
| 09 | `track_order(order_id)` | GET /orders/{id} |
| 10 | `cancel_order(order_id)` | PUT /orders/{id}/cancel |

`customer_name` is the customer's WhatsApp phone number — it identifies
their cart. The demo proves the PDF §3 scenario end to end: search the
Mechanical Keyboard (89.99 EGP) and the Gaming Mouse (49.99 EGP), add one
of each, checkout to Cairo - Maadi → order total **139.98 EGP**, real
stock deducted, cancel restores it.

## Strict rules (spec §5)

1. Gemini client uses `http_options={"api_version": "v1beta"}` — mandatory,
   otherwise Google rejects the function calls (see `agent.py`).
2. Zero Hallucination — no price/stock without a real backend call first.
3. Sessions isolated per phone: `customer_sessions[phone]`.
4. Reply in the customer's language, prices/orders in **bold**, no heavy emojis.

## Change vs the starter backend (documented, honest fix)

The starter backend's `CheckoutRequest` had **no `shipping_address` field**,
so the PDF's `checkout_cart(customer_name, shipping_address)` could not
store the address. Added `shipping_address` to `backend/models.py`
(Order column), `backend/schemas.py` (`CheckoutRequest` + `OrderResponse`)
and `backend/main.py` (stored on checkout, returned by all order endpoints).
If you already have an `ecommerce.db`, delete it and re-run `seed_data.py`
— `create_all` does not add a column to an existing database.

The backend search parameter is named `search`, so `search_products`
maps its `keyword` argument to `?search=...`.

## Grading rubric (100 points)

| Pillar | Points |
|---|---|
| Multi-Tool calling (several tools in one turn) | 25 |
| Backend integration & data safety (real stock, restore on cancel) | 20 |
| Live WhatsApp via Neonize | 20 |
| Agent governance & edge cases | 15 |
| Code quality & clean architecture | 10 |
| Docs & terminal simulator | 10 |

## Model note (verified Dec 6, 2026)

The spec asks for Gemini 2.5, but Google retired `gemini-2.5-flash` for new
accounts — `generateContent` returns 404 "no longer available to new users"
and Google itself suggests `gemini-3.5-flash-lite`. The project therefore
defaults to `gemini-3.5-flash-lite` (see `agent.py`, `.env.example`). The
tools and the architecture are unchanged. If your account still has 2.5,
set `GEMINI_MODEL=gemini-2.5-flash` in `.env`.

## Live test (Dec 6, 2026 — PASSED)

`test_live_agent.py`, real Gemini key, 3 turns against the live backend:
1. Arabic PDF scenario → 5 tool calls in one turn, order #2, **139.98 EGP**.
2. Track order #2 in Arabic → correct status, address and items.
3. Categories in English → correct list, language switched.

Two real bugs were found by this test and fixed in `agent.py`: function
results must be sent with role `"user"` (role `"function"` is rejected with
400), and the customer identity must be enforced from the phone number —
Gemini had invented `customer_name="customer_whatsapp"`, which would have
shared one cart between all customers.

## WhatsApp bot (Dec 6, 2026 — BUILT, dry-run to QR PASSED)

`bot.py` (Neonize 0.12.4) routes live WhatsApp messages to the agent:
1:1 chats only — own messages, groups and status broadcasts are ignored;
media without text gets a short bilingual note; a missing Gemini key or an
agent crash gets a friendly reply instead of killing the bot. `test_bot.py`:
**24 checks passed** (JID→phone incl. LID mapping, text extraction,
reply/ignore rules, agent wiring, QR saving, pair-code with a blocking
connect). Dry run: connects to WhatsApp in ~8s, prints the QR code (also saved
as `whatsapp-qr.txt`) and waits for the scan. One more real bug found by the
dry run and fixed: the QR art was lost when stdout was redirected — it is now
flushed explicitly. A second real bug was found by the first live pairing
attempt (Dec 6, 2026) and fixed: neonize's `connect()` blocks until the
session ends, so the old code after it (`pair_with_code`) never ran and
`--pair-phone` silently did nothing. `connect()` now runs on its own thread
and `PairPhone` is called once the socket is up. Pairing succeeded the same
day by code with the test number; the QR code itself rotates about every
20 seconds, so pairing by code is the reliable route. The session is saved
as `whatsapp-session` (no `.db` extension) and is gitignored. A third small
fix followed the first live chat (Dec 6, 2026): the agent wrote prices as
`*Name: *89.99 EGP`, leaving the price unbolded. The system prompt now shows
the exact line format (`*Mechanical Keyboard:* *89.99 EGP*`) and a one-turn
check confirms every price comes out bold-wrapped.

## Still to do

- [x] GitHub repo — https://github.com/osmanosama227-glitch/ecommerce-whatsapp-agent (pushed Dec 6, 2026, commit `13c00c4`)
- [x] Pair a real phone — done Dec 6, 2026 by pair-code (test number, `--pair-phone`)
- [ ] Test one live WhatsApp chat end to end (send the Arabic PDF scenario to the paired number)
- [ ] Demo video (3–5 min)
