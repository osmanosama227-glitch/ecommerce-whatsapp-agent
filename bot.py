"""bot.py — live WhatsApp bot for the CodeMZ capstone (SPEC-CAPSTONE-2026).

Connects the store agent (agent.py) to real WhatsApp with Neonize
(neonize 0.12.4, verified against the installed package).

How it works:
  * First run: the bot prints a QR code in the terminal. Scan it with
    WhatsApp on your phone (Linked devices -> Link a device). The session
    is saved in whatsapp-session.db, so next runs resume without a QR.
    Alternative: `python bot.py --pair-phone 2010XXXXXXX` prints an
    8-character code to type into WhatsApp instead of scanning.
  * Every direct (1:1) text message goes to agent.handle_message(phone, text)
    and the agent's reply is sent back. Sessions stay isolated per phone
    number (customer_sessions[phone] in agent.py).
  * Ignored, on purpose: the bot's own messages, group messages, and
    status broadcasts — the store agent serves one customer at a time.
  * A message with a photo/video but no text gets a short bilingual note
    asking the customer to write what they want.

Run it:
    cd backend && uvicorn main:app --reload     # terminal 1: the store API
    python bot.py                               # terminal 2: the bot
    python bot.py --pair-phone 201000000000     # ...or pair with a code
    python bot.py --new-device                  # fresh QR even if a session exists
    python bot.py --reset-session               # delete the saved session, start over

Needs GEMINI_API_KEY in .env (see .env.example). If the key is missing the
bot still connects, but it tells customers the assistant is not configured
instead of crashing.

Honest warning: Neonize is an unofficial WhatsApp client (it speaks the
WhatsApp Web protocol directly). WhatsApp can limit or ban numbers that use
unofficial clients, so prefer a secondary/test number for the demo, not
your main personal number.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

load_dotenv()

SESSION_NAME = "whatsapp-session"
QR_FILE = "whatsapp-qr.txt"
NON_TEXT_NOTE = (
    "I can help you by text — please write what you are looking for "
    "(product name, order number, ...).\n"
    "أقدر أساعدك بالكتابة — اكتب اللي بتدور عليه "
    "(اسم المنتج، رقم الأوردر، ...)."
)


def log(message: str) -> None:
    """Print one timestamped line, immediately (bot logs must not buffer)."""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


# ---------------------------------------------------------------------------
# Pure helpers (no Neonize, no network) — covered by test_bot.py.
# ---------------------------------------------------------------------------

def jid_to_phone(jid, resolve_lid=None) -> str:
    """Turn a WhatsApp JID into the customer identity string.

    A normal JID gives the phone number ("201000000000"). A LID JID
    (server "lid") has no phone number in it; with a resolver it is mapped
    to the real phone, otherwise the identity is "lid:<user>" — still unique
    per sender, so carts never mix between customers.
    """
    user = getattr(jid, "User", "") or ""
    server = getattr(jid, "Server", "") or ""
    if server == "lid":
        if resolve_lid is not None:
            try:
                mapped = resolve_lid(jid)
                if mapped is not None and getattr(mapped, "User", ""):
                    return str(mapped.User)
            except Exception:
                pass
        return f"lid:{user}"
    return str(user)


def extract_text(message) -> str | None:
    """Pull the readable text out of an incoming WhatsApp message.

    Plain text first, then a reply/quote, then a photo/video/document
    caption. Returns None when the message carries no text at all.
    """
    if message is None:
        return None

    def has(field: str) -> bool:
        try:
            return bool(message.HasField(field))
        except Exception:
            return bool(getattr(message, field, None))

    if has("conversation"):
        text = getattr(message, "conversation", "") or ""
        if text:
            return str(text)
    if has("extendedTextMessage"):
        text = getattr(getattr(message, "extendedTextMessage", None), "text", "") or ""
        if text:
            return str(text)
    for field in ("imageMessage", "videoMessage", "documentMessage"):
        if has(field):
            caption = getattr(getattr(message, field, None), "caption", "") or ""
            if caption:
                return str(caption)
    return None


def should_reply(event) -> bool:
    """Decide whether an incoming message deserves an agent reply.

    No to: our own messages, group chats, and status broadcasts.
    Yes to: direct 1:1 messages from a customer.
    """
    try:
        source = event.Info.MessageSource
    except Exception:
        return False
    if getattr(source, "IsFromMe", False):
        return False
    if getattr(source, "IsGroup", False):
        return False
    chat = getattr(source, "Chat", None)
    if chat is not None and getattr(chat, "Server", "") == "broadcast":
        return False
    return True


# ---------------------------------------------------------------------------
# The bot itself.
# ---------------------------------------------------------------------------

class StoreBot:
    """Wraps a Neonize client and routes WhatsApp messages to the agent."""

    def __init__(self, session_name: str = SESSION_NAME, new_device: bool = False) -> None:
        from neonize.client import NewClient

        self.client = NewClient(session_name, new_device=new_device)
        self.stop_event = threading.Event()
        self._register_handlers()

    # -- events ---------------------------------------------------------
    def _register_handlers(self) -> None:
        from neonize.events import (
            ConnectedEv,
            ConnectFailureEv,
            DisconnectedEv,
            LoggedOutEv,
            MessageEv,
        )

        client = self.client

        @client.event(MessageEv)
        def on_message(_client, event: MessageEv) -> None:
            self.on_message(event)

        @client.event(ConnectedEv)
        def on_connected(_client, _event) -> None:
            me = getattr(self.client, "me", None)
            log(f"Connected to WhatsApp as {me if me else 'the linked account'}.")

        @client.event(DisconnectedEv)
        def on_disconnected(_client, _event) -> None:
            log("Disconnected from WhatsApp (the client will try to reconnect).")

        @client.event(ConnectFailureEv)
        def on_connect_failure(_client, event) -> None:
            log(f"Connection failed: {event}")

        @client.event(LoggedOutEv)
        def on_logged_out(_client, _event) -> None:
            log("Logged out of WhatsApp. Delete whatsapp-session.db and pair again.")
            self.stop_event.set()

        def on_qr(_client, qr_bytes: bytes) -> None:
            self.on_qr(qr_bytes)

        client.event.qr(on_qr)

    def on_qr(self, qr_bytes: bytes) -> None:
        """Show the pairing QR code and save its raw content to a file."""
        data = qr_bytes.decode("utf-8", "replace") if isinstance(qr_bytes, bytes) else str(qr_bytes)
        try:
            Path(QR_FILE).write_text(data, encoding="utf-8")
        except Exception as exc:
            log(f"Could not save {QR_FILE}: {exc}")
        log("Scan this QR code with WhatsApp: Linked devices -> Link a device.")
        log(f"(The raw QR content is also saved in {QR_FILE}.)")
        try:
            import segno

            segno.make_qr(data).terminal(compact=True)
            # The QR art must be flushed: when stdout is redirected to a
            # file it is block-buffered, and a killed process loses it.
            sys.stdout.flush()
        except Exception as exc:
            log(f"Could not draw the QR code ({exc}). Raw content: {data}")

    # -- one incoming message -------------------------------------------
    def on_message(self, event) -> None:
        """Route one incoming WhatsApp message to the agent and reply."""
        if not should_reply(event):
            return
        source = event.Info.MessageSource
        chat_jid = source.Chat
        phone = jid_to_phone(source.Sender, resolve_lid=self._resolve_lid)
        text = extract_text(event.Message)
        pushname = getattr(source, "Pushname", "") or phone
        log(f"Message from {pushname} ({phone}): {text!r}")

        if text is None:
            self._send(chat_jid, NON_TEXT_NOTE)
            return

        self._set_typing(chat_jid, composing=True)
        try:
            from agent import get_agent

            reply = get_agent().handle_message(phone, text)
            agent = get_agent()
            for call in agent.last_tool_calls:
                log(f"  [tool] {call['tool']}({call['args']})")
        except RuntimeError as exc:
            # E.g. GEMINI_API_KEY is missing — tell the customer, don't crash.
            log(f"Agent error: {exc}")
            reply = (
                "Sorry, the assistant is not configured right now. "
                "Please try again later.\n"
                "عذراً، المساعد غير مُعد حالياً. حاول مرة أخرى لاحقاً."
            )
        except Exception as exc:  # never let one message kill the bot
            log(f"Agent failed for {phone}: {exc!r}")
            reply = (
                "Sorry, something went wrong. Could you send your message again?\n"
                "عذراً، حصل خطأ. ممكن تبعت رسالتك تاني؟"
            )
        finally:
            self._set_typing(chat_jid, composing=False)
        self._send(chat_jid, reply)

    # -- helpers ---------------------------------------------------------
    def _resolve_lid(self, jid):
        try:
            return self.client.get_pn_from_lid(jid)
        except Exception:
            return None

    def _set_typing(self, chat_jid, composing: bool) -> None:
        try:
            from neonize.client import ChatPresence, ChatPresenceMedia

            state = (
                ChatPresence.CHAT_PRESENCE_COMPOSING
                if composing
                else ChatPresence.CHAT_PRESENCE_PAUSED
            )
            self.client.send_chat_presence(
                chat_jid, state, ChatPresenceMedia.CHAT_PRESENCE_MEDIA_TEXT
            )
        except Exception:
            pass  # typing indicator is cosmetic; never block a reply

    def _send(self, chat_jid, text: str) -> None:
        try:
            self.client.send_message(chat_jid, text)
            log(f"Replied ({len(text)} chars).")
        except Exception as exc:
            log(f"Failed to send reply: {exc!r}")

    # -- lifecycle --------------------------------------------------------
    def pair_with_code(self, phone: str) -> None:
        """Pair by code instead of QR: prints the code to type in WhatsApp."""
        code = self.client.PairPhone(phone, True)
        log(f"Pair code for {phone}: {code}")
        print(f"\n    >>>  Pair code: {code}  <<<\n", flush=True)
        log("On the phone: WhatsApp -> Linked devices -> Link a device -> "
            "Link with phone number instead -> type this code.")

    def run(self, pair_phone: str | None = None) -> int:
        """Connect and serve messages until Ctrl+C or logout."""
        if not os.environ.get("GEMINI_API_KEY"):
            log("WARNING: GEMINI_API_KEY is not set (see .env.example). "
                "The bot will connect, but it cannot answer customers yet.")
        log("Connecting to WhatsApp...")
        # NOTE (Dec 6, 2026 — real bug, found live): neonize's connect()
        # BLOCKS until the session ends, so anything written after it never
        # runs. The old code called pair_with_code() after connect(), which
        # meant --pair-phone silently did nothing. connect() therefore runs
        # on its own thread, and PairPhone is called from this thread once
        # the socket is up (QR stage).
        connect_thread = threading.Thread(
            target=self._connect_guarded, daemon=True
        )
        connect_thread.start()
        if not self._wait_connected(connect_thread, timeout=30):
            log("Could not connect: client did not come up in 30s.")
            return 1
        if pair_phone:
            try:
                self.pair_with_code(pair_phone)
            except Exception as exc:
                log(f"Pair-code request failed: {exc!r}")
                return 1
        log("Bot is running. Press Ctrl+C to stop.")
        try:
            while not self.stop_event.wait(1):
                pass
        except KeyboardInterrupt:
            log("Stopping (Ctrl+C)...")
        finally:
            try:
                self.client.disconnect()
            except Exception:
                pass
        return 0

    def _connect_guarded(self) -> None:
        """Run the blocking connect() on its own thread; log failures."""
        try:
            self.client.connect()
        except Exception as exc:
            log(f"Could not connect: {exc!r}")

    def _wait_connected(self, thread, timeout: float = 30) -> bool:
        """Wait until the WhatsApp socket is up (QR stage)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.client.is_connected:
                    return True
            except Exception:
                pass
            if not thread.is_alive():
                return False
            time.sleep(0.5)
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="WhatsApp store bot (Neonize + Gemini agent).")
    parser.add_argument("--session", default=SESSION_NAME, help="Session name (the session file, no extension).")
    parser.add_argument("--pair-phone", default=None, help="Pair with an 8-digit code for this phone number instead of QR.")
    parser.add_argument("--new-device", action="store_true", help="Fresh QR even if a session is saved.")
    parser.add_argument("--reset-session", action="store_true", help="Delete the saved session file and exit.")
    args = parser.parse_args()

    if args.reset_session:
        # NOTE (Dec 6, 2026): neonize saves the session as a file named
        # exactly <session> (no .db extension) — the old code deleted
        # "<session>.db", which never exists. Delete both spellings.
        deleted = False
        for candidate in (Path(args.session), Path(f"{args.session}.db")):
            if candidate.exists():
                candidate.unlink()
                log(f"Deleted {candidate}.")
                deleted = True
        if deleted:
            log("Next run will ask for a fresh QR/code.")
        else:
            log(f"No session file {args.session} to delete.")
        return 0

    bot = StoreBot(session_name=args.session, new_device=args.new_device)
    return bot.run(pair_phone=args.pair_phone)


if __name__ == "__main__":
    raise SystemExit(main())
