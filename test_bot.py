"""test_bot.py — unit tests for bot.py message handling (no phone needed).

Covers the pure helpers and the routing logic with a fake Neonize client
and a stubbed agent, so nothing touches WhatsApp or Gemini.

Run:  python test_bot.py
"""

from __future__ import annotations

import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agent as agent_module  # noqa: E402
import bot as bot_module  # noqa: E402
from bot import extract_text, jid_to_phone, should_reply  # noqa: E402

passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    assert condition, f"FAILED: {name} {detail}"
    passed += 1
    print(f"  PASS: {name}" + (f" — {detail}" if detail else ""))


# --- fake WhatsApp objects -----------------------------------------------

class FakeJID:
    def __init__(self, user: str, server: str = "s.whatsapp.net"):
        self.User = user
        self.Server = server

    def __repr__(self):
        return f"{self.User}@{self.Server}"


class FakeSource:
    def __init__(self, chat, sender, is_from_me=False, is_group=False, pushname=""):
        self.Chat = chat
        self.Sender = sender
        self.IsFromMe = is_from_me
        self.IsGroup = is_group
        self.Pushname = pushname


class FakeInfo:
    def __init__(self, source):
        self.MessageSource = source


class FakeMessage:
    """Mimics a protobuf Message: HasField + attribute access."""

    def __init__(self, **fields):
        self._fields = fields
        for key, value in fields.items():
            setattr(self, key, value)

    def HasField(self, field: str) -> bool:
        return field in self._fields


class FakeText:
    def __init__(self, text: str):
        self.text = text


class FakeMedia:
    def __init__(self, caption: str = ""):
        self.caption = caption


class FakeEvent:
    def __init__(self, source, message):
        self.Info = FakeInfo(source)
        self.Message = message


class FakeClient:
    """Records what the bot tries to send; never touches WhatsApp."""

    def __init__(self):
        self.sent: list[tuple] = []
        self.presence: list[tuple] = []

    def send_message(self, to, text: str):
        self.sent.append((to, text))
        return {"id": "fake-id"}

    def send_chat_presence(self, jid, state, media):
        self.presence.append((jid, state, media))

    def get_pn_from_lid(self, jid):
        return FakeJID("201000000000")


class FakeAgent:
    def __init__(self, reply="fake reply", fail_with=None):
        self._reply = reply
        self._fail_with = fail_with
        self.calls: list[tuple] = []
        self.last_tool_calls = [{"tool": "search_products", "args": {"keyword": "Keyboard"}}]

    def handle_message(self, phone: str, text: str) -> str:
        self.calls.append((phone, text))
        if self._fail_with is not None:
            raise self._fail_with
        return self._reply


def make_bot(fake_client, fake_agent):
    """Build a StoreBot without a real Neonize client."""
    bot = object.__new__(bot_module.StoreBot)
    bot.client = fake_client
    bot.stop_event = threading.Event()
    agent_module.get_agent = lambda: fake_agent
    return bot


def event_for(phone="201000000000", text="hello", **source_kw):
    chat = FakeJID(phone)
    sender = FakeJID(phone)
    source = FakeSource(chat, sender, **source_kw)
    if text is None:
        message = FakeMessage(imageMessage=FakeMedia(caption=""))
    else:
        message = FakeMessage(conversation=text)
    return FakeEvent(source, message)


def main() -> int:
    print("=== Testing bot.py message handling ===\n")

    # jid_to_phone
    check("phone JID", jid_to_phone(FakeJID("201000000000")) == "201000000000")
    check("LID without resolver", jid_to_phone(FakeJID("12345", "lid")) == "lid:12345")
    check("LID with resolver",
          jid_to_phone(FakeJID("12345", "lid"), resolve_lid=lambda j: FakeJID("201000000000")) == "201000000000")
    check("LID resolver raising",
          jid_to_phone(FakeJID("12345", "lid"), resolve_lid=lambda j: (_ for _ in ()).throw(Exception("x"))) == "lid:12345")

    # extract_text
    check("conversation", extract_text(FakeMessage(conversation="hi")) == "hi")
    check("extended text", extract_text(FakeMessage(extendedTextMessage=FakeText("hello"))) == "hello")
    check("image caption", extract_text(FakeMessage(imageMessage=FakeMedia(caption="keyboard?"))) == "keyboard?")
    check("no text -> None", extract_text(FakeMessage(imageMessage=FakeMedia(caption=""))) is None)
    check("None message -> None", extract_text(None) is None)

    # should_reply
    check("1:1 message replies", should_reply(event_for()))
    check("own message ignored", not should_reply(event_for(is_from_me=True)))
    check("group ignored", not should_reply(event_for(is_group=True)))
    broadcast = FakeEvent(
        FakeSource(FakeJID("status", "broadcast"), FakeJID("201000000000")),
        FakeMessage(conversation="status"),
    )
    check("status broadcast ignored", not should_reply(broadcast))
    check("broken event ignored", not should_reply(object()))

    # on_message routing with a fake client + stubbed agent
    fake_client = FakeClient()
    fake_agent = FakeAgent(reply="*89.99 EGP*")
    bot = make_bot(fake_client, fake_agent)
    bot.on_message(event_for(text="how much is the keyboard?"))
    check("agent got phone + text", fake_agent.calls == [("201000000000", "how much is the keyboard?")])
    check("reply sent to the chat", len(fake_client.sent) == 1 and fake_client.sent[0][1] == "*89.99 EGP*")
    check("typing presence sent", len(fake_client.presence) >= 1)

    # groups and own messages never reach the agent
    fake_client.sent.clear()
    fake_agent.calls.clear()
    bot.on_message(event_for(is_group=True))
    bot.on_message(event_for(is_from_me=True))
    check("group/self never reach agent", fake_agent.calls == [] and fake_client.sent == [])

    # media without text gets the bilingual note, agent not called
    fake_client.sent.clear()
    fake_agent.calls.clear()
    bot.on_message(event_for(text=None))
    check("media -> bilingual note", len(fake_client.sent) == 1 and "أقدر أساعدك" in fake_client.sent[0][1])
    check("media does not call agent", fake_agent.calls == [])

    # agent misconfigured (no key) -> friendly message, no crash
    fake_client.sent.clear()
    bot2 = make_bot(fake_client, FakeAgent(fail_with=RuntimeError("GEMINI_API_KEY is not set")))
    bot2.on_message(event_for(text="hello"))
    check("missing key -> friendly reply",
          len(fake_client.sent) == 1 and "not configured" in fake_client.sent[0][1])

    # agent crashing -> friendly message, no crash
    fake_client.sent.clear()
    bot3 = make_bot(fake_client, FakeAgent(fail_with=ValueError("boom")))
    bot3.on_message(event_for(text="hello"))
    check("agent crash -> friendly reply",
          len(fake_client.sent) == 1 and "something went wrong" in fake_client.sent[0][1])

    # on_qr saves the raw content and draws the code
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        old = os.getcwd()
        os.chdir(tmp)
        try:
            bot4 = object.__new__(bot_module.StoreBot)
            bot4.on_qr(b"1@TEST-QR-CONTENT")
            check("QR file saved", open("whatsapp-qr.txt").read() == "1@TEST-QR-CONTENT")
        finally:
            os.chdir(old)

    # --pair-phone with a BLOCKING connect() (the real neonize behaviour):
    # run() must still request the pair code instead of waiting forever.
    class BlockingClient(FakeClient):
        """connect() never returns (like real neonize); is_connected True."""

        def __init__(self):
            super().__init__()
            self.pair_calls: list[str] = []

        @property
        def is_connected(self):
            return True

        def connect(self):
            threading.Event().wait(30)  # block like the real client

        def PairPhone(self, phone, show_push_notification):
            self.pair_calls.append(phone)
            return "12345678"

        def disconnect(self):
            pass

    blocking = BlockingClient()
    bot5 = make_bot(blocking, FakeAgent())
    old_key = os.environ.get("GEMINI_API_KEY")
    os.environ["GEMINI_API_KEY"] = "test-key"
    try:
        run_thread = threading.Thread(
            target=lambda: bot5.run(pair_phone="201099699532"), daemon=True
        )
        run_thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not blocking.pair_calls:
            time.sleep(0.2)
        check("pair-phone requested despite blocking connect()",
              blocking.pair_calls == ["201099699532"])
        bot5.stop_event.set()
        run_thread.join(timeout=5)
    finally:
        if old_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = old_key

    print(f"\nALL {passed} CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
