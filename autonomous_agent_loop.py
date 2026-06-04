# autonomous_agent_loop.py
# An autonomous observe-think-act browser agent.
#
# Goal:
#   Find the CHEAPEST book with a 5-star rating within the first 3 pages
#   of https://books.toscrape.com/.
#
# Architecture:
#   - LLM         : decides the next action from a small, fixed action set.
#   - Playwright  : executes the chosen action in a real browser.
#   - Python      : runs the loop, validates actions, maintains memory.
#
# The action space is intentionally tiny so the agent can't go off-script:
#     extract_books     - read the current page's books into memory.
#     click_next_page   - go to the next results page (if available).
#     finish            - stop the loop and return the best book found.
#
# Safety / guardrails (enforced in code, not just trusted to the LLM):
#   - MAX_PAGES = 3, MAX_STEPS = 6.
#   - Only actions in ALLOWED_ACTIONS are executed; anything else is rejected.
#   - We never click arbitrary elements, type into inputs, log in, submit
#     forms, navigate to user-supplied URLs, or try to bypass bot protection.

import json
import os

from dotenv import load_dotenv
from openai import OpenAI

from browser_controller import BrowserController


START_URL = "https://books.toscrape.com/"

# Hard limits — these stop the loop even if the LLM keeps asking to continue.
MAX_PAGES = 3
MAX_STEPS = 6

# The ONLY actions the agent is allowed to execute. Anything outside this
# set (even if the LLM returns it) is treated as an invalid action.
ALLOWED_ACTIONS = {"extract_books", "click_next_page", "finish"}

# books.toscrape.com encodes star ratings as a CSS class on the rating
# element: "star-rating One" through "star-rating Five". We translate the
# word into an integer for easy comparison.
RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

# Cheap, fast, and reliable for short JSON replies.
LLM_MODEL = "gpt-4o-mini"


# ---------------------------------------------------------------------------
# Browser actions — each one does ONE thing and returns plain data.
# ---------------------------------------------------------------------------

def extract_books(page):
    """Read every book card on the current page into a list of dicts.

    Returns a list like:
        [{"title": "...", "price": 51.77, "rating": 5, "url": "https://..."}]
    """
    books = []
    for card in page.locator("article.product_pod").all():
        title = card.locator("h3 a").get_attribute("title") or ""
        price_text = card.locator("p.price_color").inner_text().strip()
        # Price text looks like "£51.77" — strip the leading currency byte(s).
        price = float("".join(ch for ch in price_text if ch.isdigit() or ch == "."))

        # The rating word is the SECOND class on p.star-rating
        # (the first is always "star-rating" itself).
        rating_class = card.locator("p.star-rating").get_attribute("class") or ""
        rating_word = next(
            (w for w in rating_class.split() if w in RATING_WORDS),
            None,
        )
        rating = RATING_WORDS.get(rating_word, 0)

        href = card.locator("h3 a").get_attribute("href") or ""
        # The card link is relative; resolve it against the current URL so
        # the final report contains a clickable absolute URL.
        url = page.url.rsplit("/", 1)[0] + "/" + href if not href.startswith("http") else href

        books.append({
            "title": title,
            "price": price,
            "rating": rating,
            "url": url,
        })
    return books


def click_next_page(page):
    """Click the 'next' pagination button if present.

    Returns True if we successfully navigated to a next page, False otherwise.
    """
    next_link = page.locator("li.next a")
    if next_link.count() == 0:
        return False
    next_link.first.click()
    page.wait_for_load_state("networkidle")
    return True


# ---------------------------------------------------------------------------
# Memory helpers
# ---------------------------------------------------------------------------

def update_best(memory, books):
    """Among newly extracted books, keep the cheapest 5-star one seen so far."""
    five_star = [b for b in books if b["rating"] == 5]
    if not five_star:
        return
    candidate = min(five_star, key=lambda b: b["price"])
    current_best = memory["best_book"]
    if current_best is None or candidate["price"] < current_best["price"]:
        memory["best_book"] = candidate


def build_observation(page, memory):
    """A short, factual snapshot of what the agent currently sees and knows.

    This is what we hand to the LLM each turn — keep it concise so the
    model focuses on choosing the next action, not parsing a wall of text.
    """
    last = memory["last_extracted_books"]
    summary_last = (
        f"{len(last)} books on this page, "
        f"{sum(1 for b in last if b['rating'] == 5)} with 5-star rating"
        if last else "page not yet extracted"
    )
    best = memory["best_book"]
    summary_best = (
        f"{best['title']} at £{best['price']:.2f} (5 stars)"
        if best else "none yet"
    )
    return {
        "current_url": page.url,
        "current_page_number": memory["current_page"],
        "current_page_extracted": memory["current_page_extracted"],
        "pages_extracted_count": len(memory["pages_visited"]),
        "pages_visited": memory["pages_visited"],
        "steps_completed": memory["steps_completed"],
        "max_pages": MAX_PAGES,
        "max_steps": MAX_STEPS,
        "last_page_summary": summary_last,
        "best_book_so_far": summary_best,
    }


# ---------------------------------------------------------------------------
# LLM decision — asks the model to pick one action from the allowed set.
# ---------------------------------------------------------------------------

def decide_next_action(client, observation):
    """Ask the LLM to pick exactly one action from ALLOWED_ACTIONS.

    Returns a dict like {"action": "extract_books", "reason": "..."}.
    The caller is still responsible for validating the action.
    """
    system = (
        "You are an autonomous browser agent. Your goal is to find the "
        "CHEAPEST book with a 5-star rating within the first "
        f"{MAX_PAGES} pages of a catalog.\n\n"
        "You may ONLY choose one of these actions:\n"
        "  - extract_books    : read the current page's books into memory.\n"
        "  - click_next_page  : go to the next results page.\n"
        "  - finish           : stop and return the best book found.\n\n"
        "Strategy (follow strictly):\n"
        f"  1. The answer requires checking ALL {MAX_PAGES} pages. A 5-star\n"
        "     book on an earlier page is NOT necessarily the cheapest — a\n"
        "     cheaper 5-star book may exist on a later page.\n"
        "  2. If current_page_extracted is false, choose extract_books.\n"
        "  3. If current_page_extracted is true and pages_extracted_count\n"
        f"     is less than {MAX_PAGES}, choose click_next_page.\n"
        f"  4. Only choose finish when pages_extracted_count == {MAX_PAGES}\n"
        "     (or you've already been told no next page exists).\n"
        "  5. Do NOT finish early just because best_book_so_far is set.\n\n"
        "Reply with ONLY a JSON object: "
        '{"action": "<one of the allowed actions>", "reason": "<short why>"}'
    )
    user = "Current observation:\n" + json.dumps(observation, indent=2)

    response = client.chat.completions.create(
        model=LLM_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return json.loads(response.choices[0].message.content)


def is_valid_action(decision):
    """Guardrail: the LLM must return an action from the allowed set."""
    return (
        isinstance(decision, dict)
        and decision.get("action") in ALLOWED_ACTIONS
    )


# ---------------------------------------------------------------------------
# Terminal printing
# ---------------------------------------------------------------------------

def print_step(step, memory, observation, decision, executed, note=""):
    """One tidy block per loop iteration so the run is easy to read."""
    print(f"\n=== Step {step} ===")
    print(f"  Page number     : {memory['current_page']}")
    print(f"  Observation     : {observation['last_page_summary']}")
    print(f"  LLM decision    : {decision.get('action')} — "
          f"{decision.get('reason', '')}")
    print(f"  Action executed : {executed}")
    if note:
        print(f"  Note            : {note}")
    best = memory["best_book"]
    if best:
        print(f"  Best so far     : {best['title']} @ £{best['price']:.2f}")
    else:
        print("  Best so far     : (none yet)")


def print_final_report(memory):
    """Clean final summary printed once the loop exits."""
    print("\n" + "=" * 60)
    print("FINAL RESULT")
    print("=" * 60)
    best = memory["best_book"]
    if best is None:
        print("No 5-star book was found within the first "
              f"{MAX_PAGES} pages.")
        return
    print(f"  Title  : {best['title']}")
    print(f"  Price  : £{best['price']:.2f}")
    print(f"  Rating : {best['rating']} stars")
    print(f"  URL    : {best['url']}")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main():
    load_dotenv()

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Copy .env.example to .env and "
            "fill in your key."
        )
    client = OpenAI(api_key=api_key)

    # Agent memory — everything the loop needs to track across iterations.
    memory = {
        "current_page": 1,
        "pages_visited": [],
        "best_book": None,
        "last_extracted_books": [],
        "steps_completed": 0,
        "current_page_extracted": False,
    }

    agent = BrowserController()
    agent.start()

    try:
        agent.open_page(START_URL)
        print(f"Opened: {START_URL}")

        for step in range(1, MAX_STEPS + 1):
            observation = build_observation(agent.page, memory)
            decision = decide_next_action(client, observation)

            # Guardrail 1: action must be in the allowed set.
            if not is_valid_action(decision):
                print_step(
                    step, memory, observation, decision,
                    executed="(rejected — invalid action)",
                    note="LLM returned an action outside the allowed set.",
                )
                # Stop rather than guess — safer than re-prompting blindly.
                break

            action = decision["action"]
            executed = action
            note = ""

            if action == "extract_books":
                books = extract_books(agent.page)
                memory["last_extracted_books"] = books
                memory["pages_visited"].append(agent.page.url)
                memory["current_page_extracted"] = True
                update_best(memory, books)
                note = f"extracted {len(books)} books"

            elif action == "click_next_page":
                # Guardrail 2: don't exceed the page limit even if the LLM asks.
                if memory["current_page"] >= MAX_PAGES:
                    executed = "(skipped — MAX_PAGES reached)"
                    memory["steps_completed"] = step
                    print_step(step, memory, observation, decision, executed)
                    break

                moved = click_next_page(agent.page)
                if not moved:
                    executed = "(skipped — no next page)"
                    memory["steps_completed"] = step
                    print_step(step, memory, observation, decision, executed)
                    break
                memory["current_page"] += 1
                memory["current_page_extracted"] = False
                note = f"now on page {memory['current_page']}"

            elif action == "finish":
                memory["steps_completed"] = step
                print_step(step, memory, observation, decision,
                           executed="finish")
                break

            memory["steps_completed"] = step
            print_step(step, memory, observation, decision, executed, note)

        else:
            # for/else: runs only if the loop completed without `break`.
            print(f"\nReached MAX_STEPS ({MAX_STEPS}) — stopping.")

        print_final_report(memory)

    finally:
        agent.stop()


if __name__ == "__main__":
    main()
