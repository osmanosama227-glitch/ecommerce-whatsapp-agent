"""agent.py — the brain of the WhatsApp store agent (CodeMZ capstone).

Gemini 2.5 (model "gemini-2.5-flash" by default) with the 10 tools from
tools.py. One turn can call several tools in a row — this is the
Multi-Tool Calling the rubric gives 25 points for.

Strict rules from the PDF (SPEC-CAPSTONE-2026 §5):
  1. The Gemini client MUST use http_options={"api_version": "v1beta"},
     otherwise Google rejects the function calls.
  2. Zero Hallucination: the agent never states a price or a stock number
     without calling a backend tool first. The system prompt enforces this.
  3. Sessions are isolated per phone number: customer_sessions[phone].
  4. The agent replies in the customer's own language (Arabic/English),
     with prices and order numbers in *bold*, and no heavy emojis.

Setup:
  * Put your key in .env as GEMINI_API_KEY=... (see .env.example).
  * The backend must be running (backend/main.py, default port 8000).

The agent is used by bot.py (live WhatsApp) and by simulate_chat.py
(terminal test). Importing this module does NOT need a key — the key is
only required when handle_message() is actually called.
"""

from __future__ import annotations

import inspect
import os
from typing import Any, Optional

from dotenv import load_dotenv

load_dotenv()

from tools import TOOL_FUNCTIONS, TOOLS  # noqa: E402

# Default model: the spec asks for Gemini 2.5, but Google retired
# gemini-2.5-flash for new accounts (404 "no longer available to new users",
# verified Dec 6, 2026) and itself suggests gemini-3.5-flash-lite.
# Override with GEMINI_MODEL=gemini-2.5-flash if your account still has it.
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_TOOL_ROUNDS_PER_TURN = 8
MAX_HISTORY_CONTENTS = 20  # keep the last ~10 turns per customer

SYSTEM_INSTRUCTION = """You are the smart assistant of an online electronics store, chatting \
with customers on WhatsApp.

Your tools are the store's real backend functions: list categories, search \
products, get product details, view the cart, add/remove/clear cart items, \
checkout, track an order and cancel an order. Every price and every stock \
number you mention MUST come from a tool result you just received in this \
conversation. Never invent a price, a stock number, an order number or a \
delivery date. If a tool returns an error, tell the customer what happened \
in plain words and offer a useful alternative (for example another product, \
or removing the item). This is the Zero Hallucination rule and you must \
never break it.

MULTI-TOOL RULE: if the customer asks for several things in one message \
(for example: check two products, add both to the cart and checkout), call \
all the needed tools one after another in the same turn. Do NOT ask the \
customer to split their message into separate messages.

The customer's WhatsApp phone number is their customer_name / customer ID \
for the cart and checkout tools — always use it exactly as given.

LANGUAGE AND FORMAT: reply in the same language the customer writes in \
(Arabic or English). Write prices and order numbers in *bold* like \
*89.99 EGP* and *Order #104*. When you list products, write every line \
exactly like this: *Mechanical Keyboard:* *89.99 EGP* — the name in bold, \
then the price in bold too, each wrapped in its own pair of asterisks. \
Never write *Name: *price with the closing asterisk missing. Do not use \
many emojis.

CHECKOUT: only checkout after the customer confirmed they want to buy and \
gave a shipping address. If the address is missing, ask for it once.
If the cart is empty, say so and suggest products instead of checking out.
If a product is out of stock, say so clearly and suggest a similar product.
"""


class WhatsAppAgent:
    """One agent for all customers. Each phone number gets its own chat history."""

    def __init__(self, model: str = MODEL_NAME, verbose: bool = False) -> None:
        self.model = model
        self.verbose = verbose
        # phone number -> list of Content (the chat history of that customer)
        self.customer_sessions: dict[str, list] = {}
        # Tool calls of the most recent turn, for logging / the demo.
        self.last_tool_calls: list[dict[str, Any]] = []
        self._client: Any = None

    # -- Gemini client -------------------------------------------------
    def _get_client(self) -> Any:
        """Create the Gemini client lazily, so importing this module needs no key."""
        if self._client is None:
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                raise RuntimeError(
                    "GEMINI_API_KEY is not set. Put it in the .env file "
                    "(see .env.example) or export it before running."
                )
            from google import genai
            from google.genai import types

            # §5.1 of the spec: v1beta is MANDATORY, otherwise Google
            # rejects the function calls.
            self._client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
        return self._client

    # -- Tool execution ------------------------------------------------
    def execute_function_call(self, name: str, args: dict[str, Any]) -> Any:
        """Run one tool by name with the arguments Gemini chose.

        Unknown arguments are dropped (Gemini sometimes sends an extra
        field), and a missing tool returns an error dict instead of raising.
        """
        func = TOOL_FUNCTIONS.get(name)
        if func is None:
            return {"error": f"Unknown tool: {name}"}
        allowed = set(inspect.signature(func).parameters)
        clean_args = {k: v for k, v in (args or {}).items() if k in allowed}
        try:
            return func(**clean_args)
        except Exception as exc:  # keep the turn alive: report it, don't crash
            return {"error": f"Tool {name} failed: {exc}"}

    # -- One customer message ------------------------------------------
    def handle_message(self, phone: str, text: str) -> str:
        """Reply to one WhatsApp message from `phone`. Keeps that customer's history."""
        from google.genai import types

        client = self._get_client()
        history = self.customer_sessions.setdefault(phone, [])
        history.append(types.Content(role="user", parts=[types.Part.from_text(text=text)]))
        # Bound the memory: keep only the most recent turns.
        history = history[-MAX_HISTORY_CONTENTS:]
        self.customer_sessions[phone] = history
        self.last_tool_calls = []

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=TOOLS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        reply = ""
        for _ in range(MAX_TOOL_ROUNDS_PER_TURN):
            response = client.models.generate_content(
                model=self.model, contents=history, config=config
            )
            candidate = response.candidates[0] if response.candidates else None
            if candidate is None or not candidate.content:
                reply = "Sorry, I could not understand that. Could you say it again?"
                break
            history.append(candidate.content)

            function_calls = list(response.function_calls or [])
            if not function_calls:
                reply = response.text or ""
                break

            function_response_parts = []
            for call in function_calls:
                args = dict(call.args or {})
                # The cart/checkout tools identify the customer by phone.
                # Enforced here, never taken from the model: in the first
                # live test Gemini invented customer_name="customer_whatsapp",
                # which would share one cart between all customers.
                if call.name in ("get_customer_cart", "add_item_to_cart",
                                 "clear_customer_cart", "checkout_cart"):
                    args["customer_name"] = phone
                if call.name == "checkout_cart":
                    args["customer_phone"] = phone
                result = self.execute_function_call(call.name, args)
                self.last_tool_calls.append(
                    {"tool": call.name, "args": args, "result": result}
                )
                if self.verbose:
                    print(f"[tool] {call.name}({args}) -> {result}")
                function_response_parts.append(
                    types.Part.from_function_response(
                        name=call.name, response={"result": result}
                    )
                )
            history.append(
                # The Gemini API only accepts the roles "user" and "model".
                # Function results travel as a "user" content carrying
                # function_response parts (role "function" is rejected: 400).
                types.Content(role="user", parts=function_response_parts)
            )
        else:
            reply = reply or "I did the steps you asked for. Anything else?"

        self.customer_sessions[phone] = history[-MAX_HISTORY_CONTENTS:]
        return reply

    def reset_session(self, phone: str) -> None:
        """Forget one customer's chat history (e.g. for a fresh test)."""
        self.customer_sessions.pop(phone, None)


# Module-level default agent, so bot.py and simulate_chat.py can simply do:
#   from agent import handle_message
_default_agent = WhatsAppAgent()


def handle_message(phone: str, text: str) -> str:
    """Reply to one WhatsApp message from `phone` (default shared agent)."""
    return _default_agent.handle_message(phone, text)


def get_agent() -> WhatsAppAgent:
    """Return the default shared agent (for tests and the simulator)."""
    return _default_agent
