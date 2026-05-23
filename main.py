# main.py
# Entry point for the AI Browser Agent — an agentic shopping workflow.
#
# Architecture (from the prompt):
#   - LLM        : understands user intent and writes pros/cons.
#   - Playwright : controls the browser.
#   - Python     : coordinates the workflow (this file).
#
# Workflow:
#   1. Read USER_REQUEST (a sentence in plain English).
#   2. Ask the LLM to extract:
#        - product_search_query
#        - maximum_budget
#        - number_of_products
#   3. Open Amazon and search for the query.
#   4. Extract product name, price, and star rating from the results.
#   5. Drop anything above the budget.
#   6. Sort by rating (highest first) and keep the top N.
#   7. Ask the LLM for a one-sentence pro and con for each kept product.
#   8. Write the full shortlist (with pros/cons) to shopping_results.csv,
#      then print a slim summary table to the terminal.
#
# Safety notes — these limits are enforced in code:
#   - We never log in.
#   - We never click "Add to Cart" or any checkout button.
#   - If Amazon shows a CAPTCHA, we stop and report. We do NOT bypass it.

import pandas as pd
from dotenv import load_dotenv
from tabulate import tabulate

from browser_controller import BrowserController
from amazon_scraper import search_amazon, extract_products, is_captcha
from llm_client import parse_intent, generate_pros_cons


# The natural-language request from the user. Edit this string to try
# different shopping queries — the rest of the code doesn't need to change.
USER_REQUEST = "Find me three top-rated wireless mouse options under $40"

# Where the full shortlist (including LLM-generated pros/cons) is written.
# The terminal only shows a slim 4-column summary; this CSV is the full record.
OUTPUT_CSV = "shopping_results.csv"


def filter_and_rank(products, max_price, top_n):
    """Keep products under max_price, sort by rating descending, return top N.

    Pure Python — no Playwright, no LLM. Easy to unit-test on its own.
    """
    affordable = [p for p in products if p["price"] <= max_price]
    affordable.sort(key=lambda p: p["rating"], reverse=True)
    return affordable[:top_n]


def annotate_with_pros_cons(products):
    """For each product, ask the LLM for one-sentence pros and cons.

    Returns a new list of dicts that include 'pros' and 'cons' keys.
    """
    annotated = []
    for p in products:
        pc = generate_pros_cons(p)
        annotated.append({**p, **pc})
    return annotated


def render_table(products):
    """Format the shortlist as a compact ASCII table for the terminal.

    Only shows rank, shortened name, price, and rating — the at-a-glance
    summary. Pros and cons are written to the CSV instead, which keeps the
    terminal table from wrapping awkwardly on long sentences.
    """
    rows = []
    for i, p in enumerate(products, start=1):
        # Truncate the product name so the table doesn't wrap awkwardly.
        name = p["name"] if len(p["name"]) <= 60 else p["name"][:57] + "..."
        rows.append([
            i,
            name,
            f"${p['price']:.2f}",
            f"{p['rating']:.1f}",
        ])
    headers = ["#", "Product", "Price", "Rating"]
    return tabulate(rows, headers=headers, tablefmt="github")


def save_results_to_csv(products, path):
    """Persist the full shortlist (including pros/cons) to a CSV file.

    Adds an explicit 'rank' column so the CSV row order matches the order
    shown in the terminal table.
    """
    rows = [
        {
            "rank": i,
            "name": p["name"],
            "price": p["price"],
            "rating": p["rating"],
            "pros": p.get("pros", ""),
            "cons": p.get("cons", ""),
        }
        for i, p in enumerate(products, start=1)
    ]
    # index=False keeps pandas from adding an unnamed row-number column.
    pd.DataFrame(rows).to_csv(path, index=False)


def main():
    # Load OPENAI_API_KEY (and any other vars) from a local .env file.
    # Falls back to whatever is already in the environment if .env is absent.
    load_dotenv()

    print(f"User request: {USER_REQUEST}\n")

    # --- Step 1: LLM parses the request into structured fields. ---
    intent = parse_intent(USER_REQUEST)
    print(
        "Parsed intent:\n"
        f"  search query     : {intent['product_search_query']}\n"
        f"  maximum budget   : ${intent['maximum_budget']:.2f}\n"
        f"  number of items  : {intent['number_of_products']}\n"
    )

    # --- Step 2: start the browser. ---
    agent = BrowserController()
    agent.start()

    try:
        # --- Step 3: search Amazon. ---
        search_amazon(agent.page, intent["product_search_query"])

        if is_captcha(agent.page):
            print(
                "Amazon is showing a CAPTCHA / bot-check page. "
                "Stopping per safety policy — this agent will not "
                "attempt to bypass CAPTCHAs."
            )
            return

        # --- Step 4: extract product cards. ---
        products = extract_products(agent.page)
        print(f"Extracted {len(products)} product cards from the results page.")

        # If we got nothing, dump what the browser actually saw so we can
        # debug visually instead of guessing why selectors didn't match.
        if not products:
            agent.page.screenshot(path="debug.png", full_page=True)
            with open("debug.html", "w", encoding="utf-8") as f:
                f.write(agent.page.content())
            print("Saved debug.png and debug.html for inspection.")

        # --- Step 5 & 6: filter by budget, sort by rating, keep top N. ---
        shortlist = filter_and_rank(
            products,
            max_price=intent["maximum_budget"],
            top_n=intent["number_of_products"],
        )

        if not shortlist:
            print("No products matched the budget. Try a higher budget or a "
                  "different search query.")
            return

        # --- Step 7: LLM writes pros/cons for each kept product. ---
        print("Asking the LLM for pros/cons on each shortlisted product...\n")
        shortlist = annotate_with_pros_cons(shortlist)

        # --- Step 8: save the full record first, then show a slim table. ---
        # Saving before rendering means if tabulate ever fails the data is
        # already safely on disk.
        save_results_to_csv(shortlist, OUTPUT_CSV)
        print(f"Saved full results (with pros/cons) to {OUTPUT_CSV}\n")
        print(render_table(shortlist))

    finally:
        # Always close the browser, even if a step above raised an error.
        agent.stop()


if __name__ == "__main__":
    main()
