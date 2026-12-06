"""test_live_agent.py — live end-to-end test of agent.py with a REAL Gemini key.

Reads GEMINI_API_KEY from the environment ONLY. Never prints it, never
writes it to any file. The backend must be running first:
    cd backend && python seed_data.py && uvicorn main:app --reload
Then run (key passed in the environment, not on the command line):
    GEMINI_API_KEY=... python test_live_agent.py

Turn 1: the PDF §3 scenario in Arabic (search x2, add x2, checkout).
Turn 2: track the created order in Arabic (tests session memory).
Turn 3: ask for categories in English (tests language switching).
Exit code 0 only if all turns behave as specified.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import get_agent  # noqa: E402

PHONE = "live-test-customer"


def show(agent, label: str, reply: str) -> list[str]:
    print(f"\n--- {label} ---")
    tools = []
    for call in agent.last_tool_calls:
        tools.append(call["tool"])
        print(f"  [tool] {call['tool']}({call['args']})")
    print(f"Agent: {reply}")
    return tools


def main() -> int:
    agent = get_agent()
    agent.reset_session(PHONE)

    # Turn 1 — the PDF scenario, in Arabic.
    msg1 = (
        "مساء الخير، شوفلي الكيبورد الميكانيكال والماوس الجيمينج متاحين ولا لأ؟ "
        "وضيفلي واحد من كل نوع للسلة، واعمل تشيك أوت لعنواني في القاهرة - المعادي"
    )
    print(f"Customer: {msg1}")
    reply1 = agent.handle_message(PHONE, msg1)
    tools1 = show(agent, "Turn 1 (Arabic PDF scenario)", reply1)

    order_id = None
    for call in agent.last_tool_calls:
        if call["tool"] == "checkout_cart" and isinstance(call["result"], dict):
            order_id = call["result"].get("id")
    print(f"Tools used turn 1: {tools1}")
    print(f"Order created: #{order_id}")
    assert order_id, "Turn 1 did not create an order"
    assert tools1.count("search_products") >= 2, f"expected 2 searches, got {tools1}"
    assert tools1.count("add_item_to_cart") >= 2, f"expected 2 adds, got {tools1}"
    assert "checkout_cart" in tools1, f"no checkout in {tools1}"
    assert "139.98" in reply1, "total 139.98 not in the agent reply"

    # Turn 2 — track the order, still in Arabic.
    msg2 = f"ممكن تتابعلي الأوردر رقم {order_id}؟"
    print(f"\nCustomer: {msg2}")
    reply2 = agent.handle_message(PHONE, msg2)
    tools2 = show(agent, "Turn 2 (track order)", reply2)
    assert "track_order" in tools2, f"expected track_order, got {tools2}"
    assert str(order_id) in reply2, "order number not in the track reply"

    # Turn 3 — switch to English.
    msg3 = "What categories do you have?"
    print(f"\nCustomer: {msg3}")
    reply3 = agent.handle_message(PHONE, msg3)
    tools3 = show(agent, "Turn 3 (English categories)", reply3)
    assert "list_categories" in tools3, f"expected list_categories, got {tools3}"

    print(
        f"\nLIVE AGENT TEST PASSED: 3 turns, multi-tool turn 1 "
        f"({len(tools1)} tool calls), order #{order_id}, track + categories OK."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
