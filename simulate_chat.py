"""simulate_chat.py — terminal simulator for the WhatsApp store agent.

Test the chat and the tools WITHOUT a phone and WITHOUT WhatsApp:

  Interactive (needs GEMINI_API_KEY in .env, real Gemini brain):
      python simulate_chat.py
      python simulate_chat.py --phone +201000000000

  Demo of the PDF's multi-tool scenario (needs NO key, no Gemini):
  it runs the exact 5 tool steps of SPEC-CAPSTONE-2026 §3 directly
  through tools.py and prints the final reply. Use it to prove the
  pipeline works before you spend a key, and to record the demo video.
      python simulate_chat.py --demo

  The backend must be running first:
      cd backend && python seed_data.py && uvicorn main:app --reload

Interactive commands: /quit to exit, /reset to forget this customer,
/tools to list the 10 tools.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tools import (  # noqa: E402
    add_item_to_cart,
    checkout_cart,
    search_products,
)

DEMO_PHONE = "demo-customer"
DEMO_ADDRESS = "القاهرة - المعادي"


def run_pdf_scenario(phone: str = DEMO_PHONE, address: str = DEMO_ADDRESS) -> dict:
    """Run the PDF §3 scenario with the real tools, no LLM involved.

    Customer message: "Check the Mechanical Keyboard and the Gaming Mouse,
    are they available? Add one of each to the cart, and checkout to my
    address in Cairo - Maadi."
    Steps: search x2 -> add to cart x2 -> checkout -> one final reply.
    Returns {"steps": [...], "order": {...}, "reply": "..."}.
    Raises AssertionError if any step fails, so a bad pipeline is loud.
    """
    steps: list[dict] = []

    def step(name: str, result) -> dict:
        assert not (isinstance(result, dict) and "error" in result), f"{name} failed: {result}"
        steps.append({"tool": name, "result": result})
        return result

    keyboard = step(
        'search_products(keyword="Mechanical Keyboard")',
        search_products(keyword="Mechanical Keyboard"),
    )
    assert keyboard, "Mechanical Keyboard not found in the store"
    keyboard = keyboard[0]

    mouse = step(
        'search_products(keyword="Gaming Mouse")',
        search_products(keyword="Gaming Mouse"),
    )
    assert mouse, "Gaming Mouse not found in the store"
    mouse = mouse[0]

    step(
        f"add_item_to_cart(product_id={keyboard['id']}, quantity=1)",
        add_item_to_cart(phone, keyboard["id"], 1),
    )
    step(
        f"add_item_to_cart(product_id={mouse['id']}, quantity=1)",
        add_item_to_cart(phone, mouse["id"], 1),
    )
    order = step(
        f'checkout_cart(shipping_address="{address}")',
        checkout_cart(phone, address, customer_phone=phone),
    )

    total = order["total_price"]
    reply = (
        "أهلاً بك! فحصت المنتجات: "
        f"*{keyboard['name']}* (*{keyboard['price']}* ج.م) و "
        f"*{mouse['name']}* (*{mouse['price']}* ج.م)، "
        "كليهما متوفر بالمخزن. تمت إضافتهما إلى سلتك، "
        f"وتأكيد طلبك بنجاح برقم *#{order['id']}* بإجمالي *{total}* ج.م، "
        f"وجاري تجهيز الشحن لعنوانك في *{address}*."
    )
    return {"steps": steps, "order": order, "reply": reply}


def run_demo() -> int:
    """Print the PDF scenario step by step. Exit code 0 only if all steps pass."""
    print("=== CodeMZ capstone — PDF §3 multi-tool demo (tools only, no key needed) ===\n")
    print('Customer: "مساء الخير، شوفلي الكيبورد الميكانيكال والماوس الجيمينج')
    print('متاحين ولا لأ؟ وضيفلي واحد من كل نوع للسلة، واعمل تشيك أوت')
    print('لعنواني في القاهرة - المعادي"\n')
    try:
        result = run_pdf_scenario()
    except AssertionError as exc:
        print(f"DEMO FAILED: {exc}")
        return 1
    for i, s in enumerate(result["steps"], 1):
        print(f"Step {i}: {s['tool']}")
        print(f"         -> {s['result']}")
    print(f"\nOrder: #{result['order']['id']} | total {result['order']['total_price']} EGP "
          f"| status {result['order']['status']} | address {result['order']['shipping_address']}")
    print("\nAgent's final reply on WhatsApp:")
    print(result["reply"])
    print("\nDEMO PASSED: 5 tool calls in one turn, real stock deducted, real order created.")
    print("Note: this demo changed the database (checkout deducts stock). To reset it:")
    print("  cd backend && rm ecommerce.db && python seed_data.py")
    return 0


def interactive(phone: str) -> int:
    """Chat with the real Gemini agent in the terminal."""
    from agent import get_agent

    agent = get_agent()
    print("=== WhatsApp store agent — terminal simulator ===")
    print(f"Customer phone (customer_name): {phone}")
    print("Type a message as the customer. Commands: /quit, /reset, /tools")
    print("The backend must be running: cd backend && uvicorn main:app --reload\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            return 0
        if not text:
            continue
        if text == "/quit":
            print("Bye!")
            return 0
        if text == "/reset":
            agent.reset_session(phone)
            print("(history cleared for this customer)")
            continue
        if text == "/tools":
            from tools import TOOL_FUNCTIONS

            print("Tools: " + ", ".join(sorted(TOOL_FUNCTIONS)))
            continue
        try:
            reply = agent.handle_message(phone, text)
        except RuntimeError as exc:
            print(f"\nCannot chat yet: {exc}")
            print("Tip: run `python simulate_chat.py --demo` to test the tools without a key.")
            return 1
        for call in agent.last_tool_calls:
            print(f"  [tool] {call['tool']}({call['args']})")
        print(f"Agent: {reply}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Terminal simulator for the WhatsApp store agent.")
    parser.add_argument("--demo", action="store_true", help="Run the PDF multi-tool scenario without a Gemini key.")
    parser.add_argument("--phone", default="+201000000000", help="Customer phone number (customer_name).")
    args = parser.parse_args()
    if args.demo:
        return run_demo()
    return interactive(args.phone)


if __name__ == "__main__":
    raise SystemExit(main())
