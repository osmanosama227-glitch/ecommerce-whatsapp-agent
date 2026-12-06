"""test_pdf_scenario.py — live test of all 10 tools against the real backend.

Run with the backend up:
    cd backend && python seed_data.py && uvicorn main:app --reload
    python test_pdf_scenario.py        # from the project root

Checks, in order:
  1. list_categories (3 seeded categories)
  2. search_products + get_product_details (incl. unknown product -> error)
  3. add to cart, get cart (total must be 139.98 EGP, the PDF example)
  4. out-of-stock product (id 7, stock 0) -> add must fail with an error
  5. checkout with a shipping address -> real order, stock deducted by 1
  6. checkout with an empty cart -> error
  7. track_order, remove_cart_item, clear_customer_cart
  8. cancel_order -> stock restored to the pre-checkout level
Exit code 0 only if every check passes.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tools import (  # noqa: E402
    TOOL_FUNCTIONS,
    add_item_to_cart,
    cancel_order,
    checkout_cart,
    clear_customer_cart,
    get_customer_cart,
    get_product_details,
    list_categories,
    remove_cart_item,
    search_products,
    track_order,
)

PHONE = "test-customer"
ADDRESS = "Cairo - Maadi, 104"

passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    assert condition, f"FAILED: {name} {detail}"
    passed += 1
    print(f"  PASS: {name}" + (f" — {detail}" if detail else ""))


def main() -> int:
    print("=== Testing all 10 tools against the live backend ===\n")

    check("10 tools registered", len(TOOL_FUNCTIONS) == 10, str(sorted(TOOL_FUNCTIONS)))

    cats = list_categories()
    check("list_categories returns 3", isinstance(cats, list) and len(cats) == 3)

    keyboard = search_products(keyword="Mechanical Keyboard")
    check("search keyboard found", len(keyboard) == 1 and keyboard[0]["id"] == 1)
    check("keyboard price 89.99", keyboard[0]["price"] == 89.99)
    stock_before_kb = keyboard[0]["stock"]

    mouse = search_products(keyword="Gaming Mouse")
    check("search mouse found", len(mouse) == 1 and mouse[0]["id"] == 2)
    check("mouse price 49.99", mouse[0]["price"] == 49.99)
    stock_before_mouse = mouse[0]["stock"]

    details = get_product_details(1)
    check("get_product_details(1)", details["name"] == "Mechanical Keyboard")
    missing = get_product_details(999)
    check("unknown product -> error", isinstance(missing, dict) and "error" in missing)

    clear_customer_cart(PHONE)
    cart = get_customer_cart(PHONE)
    check("cart starts empty", cart["total_items"] == 0 and cart["total_price"] == 0.0)

    # Edge case: product 7 (Bluetooth Speaker) has stock 0.
    no_stock = add_item_to_cart(PHONE, 7, 1)
    check("out-of-stock add -> error", isinstance(no_stock, dict) and "error" in no_stock,
          str(no_stock.get("error")))

    added1 = add_item_to_cart(PHONE, 1, 1)
    check("add keyboard", added1.get("subtotal") == 89.99)
    added2 = add_item_to_cart(PHONE, 2, 1)
    check("add mouse", added2.get("subtotal") == 49.99)

    cart = get_customer_cart(PHONE)
    check("cart total is 139.98 (PDF example)", cart["total_price"] == 139.98,
          f"got {cart['total_price']}")

    # remove + re-add, to cover remove_cart_item
    removed = remove_cart_item(cart["items"][0]["id"])
    check("remove_cart_item", "error" not in removed)
    cart = get_customer_cart(PHONE)
    check("cart has 1 item after remove", cart["total_items"] == 1)
    add_item_to_cart(PHONE, 1, 1)
    check("re-add keyboard", get_customer_cart(PHONE)["total_price"] == 139.98)

    order = checkout_cart(PHONE, ADDRESS, customer_phone=PHONE)
    check("checkout created order", isinstance(order, dict) and "id" in order, f"order #{order.get('id')}")
    check("checkout stored shipping address", order.get("shipping_address") == ADDRESS)
    check("checkout total 139.98", order["total_price"] == 139.98)
    check("checkout status pending", order["status"] == "pending")

    kb_after = get_product_details(1)
    mouse_after = get_product_details(2)
    check("stock deducted: keyboard -1", kb_after["stock"] == stock_before_kb - 1)
    check("stock deducted: mouse -1", mouse_after["stock"] == stock_before_mouse - 1)

    empty_checkout = checkout_cart(PHONE, ADDRESS)
    check("empty-cart checkout -> error", isinstance(empty_checkout, dict) and "error" in empty_checkout)

    tracked = track_order(order["id"])
    check("track_order finds it", tracked["id"] == order["id"] and tracked["status"] == "pending")
    unknown_order = track_order(99999)
    check("unknown order -> error", isinstance(unknown_order, dict) and "error" in unknown_order)

    cancelled = cancel_order(order["id"])
    check("cancel_order", cancelled["status"] == "cancelled")
    check("stock restored: keyboard", get_product_details(1)["stock"] == stock_before_kb)
    check("stock restored: mouse", get_product_details(2)["stock"] == stock_before_mouse)

    cleared = clear_customer_cart(PHONE)
    check("clear_customer_cart", "error" not in cleared)
    check("cart empty at end", get_customer_cart(PHONE)["total_items"] == 0)

    print(f"\nALL {passed} CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
