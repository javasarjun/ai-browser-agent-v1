# llm_client.py
# A small wrapper around the OpenAI API.
#
# This file isolates ALL the LLM-specific code in one place so:
#   - main.py can stay focused on the workflow.
#   - You could later swap OpenAI for another provider by editing
#     only this file.
#
# Two functions are exposed:
#   parse_intent(user_request)   -> structured fields for the workflow
#   generate_pros_cons(product)  -> one-sentence pros and cons

import json
import os

from openai import OpenAI


# Cheap, fast, and good at returning JSON. Change this if you want
# a stronger model — e.g. "gpt-4o" or "gpt-4.1".
DEFAULT_MODEL = "gpt-4o-mini"


# We keep a single OpenAI client object and reuse it across calls.
# It's created lazily (only when first needed) so importing this file
# never fails — even if you haven't set OPENAI_API_KEY yet.
_client = None


def _get_client():
    """Return a cached OpenAI client, creating it on first use."""
    global _client
    if _client is None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Copy .env.example to .env "
                "and fill in your key."
            )
        _client = OpenAI(api_key=api_key)
    return _client


def parse_intent(user_request, model=DEFAULT_MODEL):
    """Turn a natural-language shopping request into structured fields.

    Example:
        >>> parse_intent("Find me three top-rated wireless earbuds under $80")
        {
            "product_search_query": "wireless earbuds",
            "maximum_budget": 80.0,
            "number_of_products": 3,
        }
    """
    # The system prompt tells the model EXACTLY what shape we want back.
    # Using response_format=json_object forces a valid JSON reply.
    system = (
        "You convert a user's shopping request into structured JSON. "
        "Reply with ONLY a JSON object — no prose, no markdown fences. "
        "Use these exact keys:\n"
        '  "product_search_query": SHORT product keywords for Amazon search.\n'
        "      Include ONLY the product category and important attributes\n"
        "      (e.g. 'wireless earbuds', 'standing desk 60 inch').\n"
        "      DO NOT include words like 'top-rated', 'best', 'cheap',\n"
        "      'under $X', or any price/rating language — those become\n"
        "      structured filters below, not search terms.\n"
        '  "maximum_budget": price ceiling in USD as a number (no $ sign).\n'
        '  "number_of_products": how many products to return (integer).\n'
        "If a field is not mentioned by the user, pick a sensible default."
    )

    response = _get_client().chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_request},
        ],
    )

    # The model returns JSON as a string; parse it into a Python dict.
    data = json.loads(response.choices[0].message.content)

    # Normalize the types so downstream code can trust them.
    return {
        "product_search_query": str(data["product_search_query"]),
        "maximum_budget": float(data["maximum_budget"]),
        "number_of_products": int(data["number_of_products"]),
    }


def generate_pros_cons(product, model=DEFAULT_MODEL):
    """Write one sentence of pros and one sentence of cons for a product.

    `product` is a dict like:
        {"name": "...", "price": 79.99, "rating": 4.5}

    Returns:
        {"pros": "...", "cons": "..."}
    """
    system = (
        "You write a ONE-sentence pro and a ONE-sentence con for a product, "
        "based only on what a shopper can reasonably infer from its name, "
        "price, and star rating. Be specific and avoid generic filler. "
        "Reply with ONLY a JSON object using the keys 'pros' and 'cons'."
    )
    user = (
        f"Name: {product['name']}\n"
        f"Price: ${product['price']:.2f}\n"
        f"Rating: {product['rating']:.1f} / 5"
    )

    response = _get_client().chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )

    data = json.loads(response.choices[0].message.content)
    return {
        "pros": str(data.get("pros", "")),
        "cons": str(data.get("cons", "")),
    }
