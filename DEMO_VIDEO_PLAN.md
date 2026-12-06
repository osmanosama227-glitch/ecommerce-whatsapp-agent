# Demo video plan — CodeMZ WhatsApp Agent (3–5 min)

Goal: one screen recording that shows the whole flow working live —
backend running → pairing → one multi-tool message → database updating.

## Important: record in ONE quick take

The WhatsApp session only lasts about 3 minutes of activity before the
linked device is removed (seen twice on Dec 6, 2026: logouts at 03:21:23
and 03:32:00, server error `device_removed`). So start the recorder
BEFORE pairing, and send the Arabic message the moment pairing succeeds.
If the session drops mid-take, re-pair and re-record that segment.

## Before you press record

- Backend running on the laptop (`uvicorn`, port 8000) and the bot ready
  to pair (`bot.py --pair-phone 201099699532`).
- The second phone (customer) has this message ready to paste:

  > مساء الخير، شوفلي الكيبورد الميكانيكال والماوس الجيمينج متاحين ولا لأ؟
  > وضيفلي واحد من كل نوع للسلة، واعمل تشيك أوت لعنواني في القاهرة - المعادي

- A database viewer open on `backend\ecommerce.db` (e.g. DB Browser for
  SQLite), showing the `orders` and `products` tables.
- Do NOT show the `.env` file, the API key, or any password on screen.

## Shots (total 3–5 min)

1. **0:00–0:30 — backend running.** Terminal with uvicorn, then the
   browser on `http://localhost:8000/categories` showing the 3 categories.
2. **0:30–1:30 — pairing.** The pair code in `bot.log`, typed into the
   test phone (WhatsApp → Linked devices → Link a device → Link with
   phone number instead), then `Login event: success` in the log.
3. **1:30–3:00 — the multi-tool message.** Send the Arabic message from
   the customer phone. Show the bot replying with the order confirmation:
   keyboard + mouse, total **139.98 EGP**. This is the 25-point part —
   one message, five tool calls (search ×2, add ×2, checkout).
4. **3:00–4:00 — the database updating.** Refresh the viewer: a new row
   in `orders` (total 139.98, shipping address "القاهرة - المعادي") and
   the stock deducted in `products` — keyboard 12 → 11, mouse 25 → 24.
5. **4:00–4:30 — close.** The GitHub repo on screen:
   `github.com/osmanosama227-glitch/ecommerce-whatsapp-agent`.

## Recording tools

- Laptop screen: Windows Game Bar (`Win+G`) or OBS.
- Customer phone: its own screen recorder, or just film the phone with
  the laptop camera while the message is sent.
- Edit the segments together if the session drops; the final cut must
  still be 3–5 minutes and show the real flow, not a simulation.
