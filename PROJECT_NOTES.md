# CodeMZ Capstone — Autonomous WhatsApp AI Agent for E-Commerce
## SPEC-CAPSTONE-2026 | AI Agents Development with Python | Graded: 100 points

Source PDF: `workspace/user/files/CodeMZ_Internships__1.pdf` (5 pages, Nov 16, 2026)
Starter backend: downloaded from the PDF's Google Drive link — unpacked in `backend/`
(the original zip was removed from the repo for cleanliness; the Drive link above is the source).

GitHub repo: **https://github.com/osmanosama227-glitch/ecommerce-whatsapp-agent**
(public, created by Osman Dec 6, 2026; pushed from his laptop via a one-time
Windows Scheduled Task, commit `13c00c4` — all 17 files verified on the remote,
no `.env` or `.db` files). Note: the push job ran twice (manual start + its
1-minute trigger) — the first push succeeded, the second was rejected
("fetch first") because the files were already there; the laptop folder was
reset to the remote commit and the task removed. Lesson: start the task
manually OR let its trigger fire, never both.

## ✅ BUILT Dec 6, 2026 — tools.py + agent.py + simulate_chat.py
- `tools.py` — all 10 tools, Type Hints + Docstrings, registry `TOOL_FUNCTIONS`.
- `agent.py` — Gemini 2.5-flash, `http_options={"api_version": "v1beta"}` (mandatory),
  per-phone sessions `customer_sessions[phone]`, manual multi-tool loop (up to 8 tool
  rounds per turn), Zero-Hallucination system prompt, Arabic/English + *bold* prices.
- `simulate_chat.py` — terminal simulator + `--demo` (PDF §3 scenario, no key needed).
- `test_pdf_scenario.py` — **30 checks, ALL PASSED** live against the backend
  (Dec 6): 10 tools registered, cart total 139.98 EGP, stock deducted on checkout,
  restored on cancel, out-of-stock / unknown product / empty-cart errors handled.
- `--demo` PASSED: 5 tool calls in one turn, order created, Arabic final reply.
- Agent plumbing verified: tool dispatch works, unknown tool / extra args handled,
  no-key error is a clear message, and a dummy key reaches Google and comes back
  `400 API_KEY_INVALID` — i.e. everything works except a real key is still missing.
- Fresh-folder check PASSED: clean copy (no .env, no .db) → seed → demo → 30 checks.
- Backend fix applied: `shipping_address` added to Order model/schemas/checkout.
- STILL TO DO: pair a real phone and test one live WhatsApp chat end to end,
  demo video (3–5 min). GitHub repo is DONE — see the repo link above.
- BOT BUILT Dec 6, 2026 (bot.py, Neonize 0.12.4, API verified against the
  installed package): QR login (+ --pair-phone code alternative), 1:1 chats
  only, groups/own messages/status ignored, media-without-text gets a bilingual
  note, missing key / agent crash → friendly reply, typing indicator.
  test_bot.py 24/24 checks passed. Dry run reached the QR step: connected in
  ~8s, QR printed + saved to whatsapp-qr.txt, waits for scan. One bug found by
  the dry run and fixed: QR art was lost when stdout was redirected (now flushed).
  Second real bug found by the first live pairing attempt (Dec 6, 2026) and
  fixed: neonize's connect() BLOCKS until the session ends, so pair_with_code()
  written after it never ran and --pair-phone silently did nothing. Fix:
  connect() on its own thread, PairPhone from the main thread once
  is_connected. Pairing then succeeded by code with the test number; the QR
  rotates about every 20s, so pairing by code is the reliable route. The
  session file is named whatsapp-session (no .db) — .gitignore now covers it
  plus whatsapp-qr.txt, and --reset-session deletes both spellings. Third
  small fix after the first live chat (Dec 6, 2026): the agent wrote prices
  as `*Name: *89.99 EGP`, leaving the price unbolded — the system prompt now
  shows the exact line format and a one-turn check confirms every price
  comes out as `*89.99 EGP*`.
  Warning recorded: Neonize is unofficial, prefer a test/secondary number.
- LIVE TEST PASSED Dec 6, 2026 (test_live_agent.py, real key, 3 turns): Arabic PDF
  scenario → 5 tool calls in one turn, order #2, 139.98 EGP; track order in Arabic OK;
  categories in English OK. Two real bugs found and fixed in agent.py: function
  results must use role "user" (role "function" → 400), and customer identity must be
  enforced from the phone — Gemini had invented customer_name="customer_whatsapp".
  MODEL CHANGE: Google retired gemini-2.5-flash for new accounts (404, verified via
  REST: 2.5-flash and 2.5-flash-lite both 404, 3.5-flash-lite 200); project now
  defaults to gemini-3.5-flash-lite, override with GEMINI_MODEL.
- SECURITY: the key Osman sent Dec 6 was pasted in chat (value NOT saved anywhere —
  used transiently only for the test, no file/.env/memory entry). He must delete it
  in Google AI Studio and make a fresh one stored only in .env.

## What the project is
Build a WhatsApp AI agent (Gemini 2.5 + Neonize) that sits next to a ready-made
FastAPI + SQLite e-commerce backend and serves customers 24/7 in Arabic and English.
The agent must understand natural language, manage carts, finish orders and track
shipments — using only real backend calls. **Zero Hallucination:** never invent a
price or a stock number; always call the backend first.

## Architecture — 4 layers
1. **INGRESS** — WhatsApp via Neonize, QR login, sessions isolated per phone number
2. **REASONER** — Gemini 2.5, understands intent, manages chat memory, picks tools
3. **TOOLS** — 10 Python functions in `tools.py` (Type Hints + Docstrings), HTTP calls to the backend
4. **BACKEND** — FastAPI + SQLite, real stock deduction

## The 10 mandatory tools (tools.py)
| # | Tool | Endpoint |
|---|---|---|
| 01 | list_categories() | GET /categories |
| 02 | search_products(keyword, category_id, in_stock_only) | GET /products |
| 03 | get_product_details(product_id) | GET /products/{id} |
| 04 | get_customer_cart(customer_name) | GET /cart/{name} |
| 05 | add_item_to_cart(customer_name, product_id, quantity=1) | POST /cart/items |
| 06 | remove_cart_item(item_id) | DELETE /cart/items/{id} |
| 07 | clear_customer_cart(customer_name) | DELETE /cart/{name} |
| 08 | checkout_cart(customer_name, shipping_address) | POST /orders/checkout |
| 09 | track_order(order_id) | GET /orders/{id} |
| 10 | cancel_order(order_id) | PUT /orders/{id}/cancel |

## The key test — Multi-Tool Calling in ONE turn
Customer (WhatsApp): "مساء الخير، شوفلي الكيبورد الميكانيكال والماوس الجيمينج
متاحين ولا لأ؟ وضيفلي واحد من كل نوع للسلة، واعمل تشيك أوت لعنواني في القاهرة - المعادي"
Agent must do in one turn, without asking the customer to split the message:
search ×2 → add to cart ×2 → checkout → one final reply with order #104, total 139.98 EGP.

## Strict rules (Governance)
1. Gemini client must use `http_options={"api_version": "v1beta"}` or Google rejects tool calls.
2. Zero Hallucination — no price/stock without a real backend call.
3. Sessions isolated per phone: `customer_sessions[phone]`.
4. Reply in the customer's language (Arabic/English), prices/orders in **bold**, no heavy emojis.

## Required repo layout
```
ecommerce-whatsapp-agent/
├── backend/            # starter backend (already here)
│   ├── main.py, models.py, database.py, schemas.py, seed_data.py
├── tools.py            # the 10 tools
├── agent.py            # Gemini brain + customer sessions
├── bot.py              # live WhatsApp via Neonize (QR scan)
├── simulate_chat.py    # terminal simulator, test chat/tools without a phone
├── requirements.txt    # google-genai, neonize, requests, fastapi
├── .env.example        # env template, NO secrets
└── README.md
```

## Grading rubric — 100 points
| Pillar | Points | What earns it |
|---|---|---|
| 1. Multi-Tool calling | 25 | >1 tool in one message, smoothly, correct params |
| 2. Backend integration & data safety | 20 | real API calls, real stock deduction, stock restored on cancel |
| 3. Live WhatsApp via Neonize | 20 | stable QR connection, sessions isolated by phone |
| 4. Agent governance & edge cases | 15 | out-of-stock / empty cart handled smartly, customer's language |
| 5. Code quality & clean architecture | 10 | clean structure, Docstrings, Type Hints, .env via dotenv |
| 6. Docs & terminal simulator | 10 | organised README, working simulate_chat.py |

## Submission checklist
1. Clean GitHub repo + strict `.gitignore` (never upload `.env` or the database). — DONE, Dec 6, 2026: https://github.com/osmanosama227-glitch/ecommerce-whatsapp-agent
2. Recorded demo video, 3–5 min: backend running, QR scan, one multi-tool message, database updating.
3. Full README: install/setup steps, commands to run server, simulator and WhatsApp bot.

## Starter backend — VERIFIED live by Milo, Dec 6, 2026
Fresh venv, `seed_data.py` → 3 categories, 7 products. Full PDF scenario run end-to-end:
search Mechanical Keyboard (89.99 EGP, stock 12) + Wireless Gaming Mouse (49.99, stock 25)
→ cart total **139.98 EGP** (exactly the PDF example) → checkout order #1
→ stock 12→11 and 25→24 → cancel order → stock restored to 12.
All endpoints work: categories, products search, cart, checkout (`/orders/checkout` and `/checkout`), track, cancel.

## ⚠️ Two mismatches between the PDF and the real backend — must handle in tools.py
1. **checkout has NO shipping_address field.** `CheckoutRequest` in `schemas.py` is only
   `customer_name` + `customer_phone`. The PDF's `checkout_cart(customer_name, shipping_address)`
   cannot send the address to this backend. Fix options: (a) add `shipping_address: Optional[str]`
   to `CheckoutRequest` and store it on the Order, or (b) keep the address only in the agent's
   reply. Option (a) is cleaner and keeps the demo honest.
2. **search param is named `search`, not `keyword`.** Backend: `GET /products?search=...`.
   So `search_products(keyword=...)` must map keyword → `search` query param.

## Next steps (in order)
1. Add a real Gemini API key (Osman to provide via secure card) and run the live
   end-to-end agent test: `python simulate_chat.py` with the PDF message in Arabic.
2. Write `bot.py` (Neonize) + QR login with a test WhatsApp number.
3. Demo video (3–5 min). GitHub repo is done — see the repo link at the top.
