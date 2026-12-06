"""tools.py — the 10 mandatory tools for the CodeMZ capstone (SPEC-CAPSTONE-2026).

Each tool is one Python function with Type Hints and a precise Docstring, so
Gemini can extract its schema automatically. Every tool is a thin wrapper over
a real FastAPI endpoint of the e-commerce backend — no invented prices, no
invented stock (Zero Hallucination policy).

Backend URL comes from the BACKEND_URL environment variable
(default: http://127.0.0.1:8000, the local FastAPI server).

Two mappings to know (the PDF spec and the real backend differ slightly):
  * search_products(keyword=...) calls GET /products?search=... — the backend
    query parameter is named "search", not "keyword".
  * checkout_cart(customer_name, shipping_address) posts to /orders/checkout.
    The starter backend did not accept a shipping address, so a
    shipping_address field was added to backend/schemas.py and backend/models.py.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import requests

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT = 15  # seconds


def _request(method: str, path: str, **kwargs: Any) -> dict | list:
    """Send one HTTP call to the backend and return its JSON.

    On an HTTP error the backend's error detail is returned as
    {"error": "..."} instead of raising, so the agent can explain the
    problem to the customer in plain words (for example: out of stock,
    empty cart, order not found) instead of crashing.
    """
    url = f"{BACKEND_URL}{path}"
    try:
        response = requests.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        return {"error": f"Backend is not reachable at {BACKEND_URL}: {exc}"}
    try:
        data = response.json()
    except ValueError:
        data = {"message": response.text}
    if response.status_code >= 400:
        detail = data.get("detail", data) if isinstance(data, dict) else data
        return {"error": str(detail)}
    return data


def list_categories() -> list:
    """List all store categories currently available.

    Returns a list of categories, each with id, name and description.
    Use it when the customer asks what the store sells or wants to browse
    by category. Takes no parameters.
    """
    return _request("GET", "/categories")


def search_products(
    keyword: Optional[str] = None,
    category_id: Optional[int] = None,
    in_stock_only: bool = False,
) -> list:
    """Search products by name keyword and/or category, optionally in-stock only.

    Args:
        keyword: Part of the product name to search for, e.g. "Keyboard".
        category_id: Only return products of this category id.
        in_stock_only: If True, only return products with stock greater than 0.

    Returns a list of products, each with id, name, description, price,
    stock and category_id. Prices and stock come from the real database.
    """
    params: dict[str, Any] = {}
    if keyword:
        # The backend names this query parameter "search", not "keyword".
        params["search"] = keyword
    if category_id is not None:
        params["category_id"] = category_id
    if in_stock_only:
        params["in_stock_only"] = True
    return _request("GET", "/products", params=params)


def get_product_details(product_id: int) -> dict:
    """Get the full details of one product by its id.

    Args:
        product_id: The product id, e.g. 1 for the Mechanical Keyboard.

    Returns the product with id, name, description, price, stock and
    category_id, or {"error": ...} if the product does not exist.
    Always call this (or search_products) before quoting a price or a
    stock number to the customer.
    """
    return _request("GET", f"/products/{product_id}")


def get_customer_cart(customer_name: str) -> dict:
    """Show the customer's shopping cart: its items and the total price.

    Args:
        customer_name: The customer's WhatsApp ID (their phone number),
            which identifies their cart.

    Returns a cart summary with customer_name, items (each with id,
    product_id, product_name, unit_price, quantity, subtotal),
    total_items and total_price.
    """
    return _request("GET", f"/cart/{customer_name}")


def add_item_to_cart(
    customer_name: str, product_id: int, quantity: int = 1
) -> dict:
    """Add a quantity of a product to the customer's cart, checking stock first.

    Args:
        customer_name: The customer's WhatsApp ID (their phone number).
        product_id: The product id to add.
        quantity: How many units to add. Defaults to 1.

    Returns the added cart item with product_name, unit_price, quantity
    and subtotal, or {"error": ...} if the product is missing or there
    is not enough stock.
    """
    payload = {
        "customer_name": customer_name,
        "product_id": product_id,
        "quantity": quantity,
    }
    return _request("POST", "/cart/items", json=payload)


def remove_cart_item(item_id: int) -> dict:
    """Remove one specific line from the shopping cart by its line id.

    Args:
        item_id: The cart line id (the "id" field of a cart item, not the
            product id). Get it from get_customer_cart first.

    Returns a confirmation message, or {"error": ...} if the line is not found.
    """
    return _request("DELETE", f"/cart/items/{item_id}")


def clear_customer_cart(customer_name: str) -> dict:
    """Empty the customer's whole shopping cart so they can start over.

    Args:
        customer_name: The customer's WhatsApp ID (their phone number).

    Returns a confirmation message.
    """
    return _request("DELETE", f"/cart/{customer_name}")


def checkout_cart(
    customer_name: str,
    shipping_address: str,
    customer_phone: Optional[str] = None,
) -> dict:
    """Place the order: confirm the purchase, deduct the real stock and
    create an order number.

    Args:
        customer_name: The customer's WhatsApp ID (their phone number).
        shipping_address: The delivery address, e.g. "Cairo - Maadi, 104".
        customer_phone: The customer's phone number, if known.

    Returns the created order with id, customer_name, shipping_address,
    total_price, status and items, or {"error": ...} if the cart is empty
    or a product ran out of stock. Only call this after the customer
    confirmed they want to buy.
    """
    payload: dict[str, Any] = {
        "customer_name": customer_name,
        "shipping_address": shipping_address,
    }
    if customer_phone is not None:
        payload["customer_phone"] = customer_phone
    return _request("POST", "/orders/checkout", json=payload)


def track_order(order_id: int) -> dict:
    """Check the current status of an order by its order number.

    Args:
        order_id: The order number the customer received at checkout.

    Returns the order with id, customer_name, shipping_address,
    total_price, status and items, or {"error": ...} if not found.
    """
    return _request("GET", f"/orders/{order_id}")


def cancel_order(order_id: int) -> dict:
    """Cancel an active order and return its reserved quantities to stock.

    Args:
        order_id: The order number to cancel.

    Returns the cancelled order. The backend restores the stock of every
    item in the order automatically.
    """
    return _request("PUT", f"/orders/{order_id}/cancel")


# Registry used by agent.py: tool name -> function.
TOOL_FUNCTIONS: dict[str, Any] = {
    "list_categories": list_categories,
    "search_products": search_products,
    "get_product_details": get_product_details,
    "get_customer_cart": get_customer_cart,
    "add_item_to_cart": add_item_to_cart,
    "remove_cart_item": remove_cart_item,
    "clear_customer_cart": clear_customer_cart,
    "checkout_cart": checkout_cart,
    "track_order": track_order,
    "cancel_order": cancel_order,
}

# Same functions as a list, for passing to Gemini as tools.
TOOLS: list[Any] = list(TOOL_FUNCTIONS.values())
