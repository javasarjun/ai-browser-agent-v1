# amazon_scraper.py
# Amazon-specific browser actions: open the home page, type into the search
# box, submit, and read product cards from the results.
#
# Safety policy (enforced here):
#   - Read-only. We never log in, click "Add to Cart", or proceed to checkout.
#   - If Amazon shows a CAPTCHA / bot-check page, we DETECT it and stop.
#     We do NOT try to solve it or bypass it.

import re

AMAZON_HOME = "https://www.amazon.com"

# Amazon occasionally tweaks its DOM. We try these in order and use the
# first selector that actually returns rows.
SEARCH_RESULT_SELECTORS = [
    'div[data-component-type="s-search-result"]',
    'div.s-result-item[data-asin]:not([data-asin=""])',
]


def is_captcha(page):
    """Return True if Amazon is currently showing a bot-check / CAPTCHA page."""
    # Amazon's CAPTCHA page has a recognizable title and a known form action.
    title = (page.title() or "").lower()
    if "robot check" in title or "captcha" in title:
        return True
    if page.query_selector('form[action*="/errors/validateCaptcha"]'):
        return True
    return False


def search_amazon(page, query):
    """Open Amazon and run a search for `query`.

    This function only navigates and submits — it does NOT extract anything.
    Keeping navigation and extraction separate makes each step easy to test
    and easy to explain.
    """
    # Step 1: load the Amazon home page.
    page.goto(AMAZON_HOME, wait_until="domcontentloaded", timeout=30000)

    # If Amazon is challenging us, stop here — caller will handle it.
    if is_captcha(page):
        return

    # Step 2: type the query into the main search box.
    # The search box ID has been stable on Amazon for years.
    page.fill("#twotabsearchtextbox", query)

    # Step 3: submit the search by pressing Enter. This is equivalent to
    # clicking the magnifying-glass button next to the search box.
    page.press("#twotabsearchtextbox", "Enter")

    # Wait for the results page to settle before returning.
    page.wait_for_load_state("domcontentloaded")


def extract_products(page, limit=20):
    """Read up to `limit` product cards from an Amazon search-results page.

    Returns a list of dicts:
        [{"name": str, "price": float, "rating": float}, ...]

    Cards missing a price or rating are skipped — we can't compare them
    against a budget or sort them by rating without those fields.
    """
    if is_captcha(page):
        print("[scraper] CAPTCHA / bot-check page detected — aborting extraction.")
        return []

    # Try each known selector in order — use the first one that matches.
    cards = []
    used_selector = None
    for selector in SEARCH_RESULT_SELECTORS:
        try:
            page.wait_for_selector(selector, timeout=10000)
        except Exception:
            continue
        found = page.query_selector_all(selector)
        if found:
            cards = found
            used_selector = selector
            break

    print(f"[scraper] Raw card count: {len(cards)} (selector: {used_selector})")
    if not cards:
        return []

    # Count WHY we skip cards, so a zero-result run tells us the real story
    # (no price, no rating, sponsored ad row with no title, etc.).
    skipped = {"no_name": 0, "no_price": 0, "no_rating": 0, "bad_value": 0}

    products = []
    for card in cards[:limit]:
        # The card's <h2> contains the product title. Some sponsored cards
        # use a different wrapper, so we fall back to a known span class.
        name_el = card.query_selector("h2") \
            or card.query_selector("span.a-text-normal")
        # The visible price lives in a hidden ".a-offscreen" span like "$79.99".
        price_el = card.query_selector(".a-price > .a-offscreen")

        if not name_el:
            skipped["no_name"] += 1
            continue
        if not price_el:
            skipped["no_price"] += 1
            continue

        # Ratings are tricky — Amazon hides the textual rating from sighted
        # users (showing only star graphics) and exposes it through several
        # different mechanisms. _extract_rating tries them in order.
        rating = _extract_rating(card)
        if rating is None:
            skipped["no_rating"] += 1
            continue

        name = name_el.inner_text().strip()
        price = _parse_price(price_el.inner_text())

        if price is None:
            skipped["bad_value"] += 1
            continue

        products.append({"name": name, "price": price, "rating": rating})

    print(f"[scraper] Kept {len(products)} cards; skipped {skipped}")
    return products


def _extract_rating(card):
    """Pull a numeric star rating out of an Amazon product card.

    Amazon exposes the same rating in three different ways depending on the
    layout and locale. We try each in turn and return the first one that
    parses to a number. Returns None if no rating could be found.
    """
    # Strategy 1: the visually-hidden alt-text span, e.g.
    #   <span class="a-icon-alt">4.5 out of 5 stars</span>
    # Important: we use text_content(), NOT inner_text(), because the span
    # is hidden via CSS and inner_text() ignores hidden text.
    alt_el = card.query_selector(".a-icon-star-small .a-icon-alt") \
        or card.query_selector(".a-icon-star .a-icon-alt") \
        or card.query_selector("i.a-icon-star .a-icon-alt")
    if alt_el:
        rating = _parse_rating(alt_el.text_content() or "")
        if rating is not None:
            return rating

    # Strategy 2: an aria-label on a parent link or popover trigger, e.g.
    #   <a aria-label="4.5 out of 5 stars">
    aria_el = card.query_selector('[aria-label*="out of 5 stars"]')
    if aria_el:
        rating = _parse_rating(aria_el.get_attribute("aria-label") or "")
        if rating is not None:
            return rating

    # Strategy 3: Amazon encodes the rating in the icon's class name, e.g.
    #   <i class="a-icon a-icon-star-small a-star-small-4-5">
    # which means 4.5 stars.
    star_el = card.query_selector("i[class*='a-star-']")
    if star_el:
        class_attr = star_el.get_attribute("class") or ""
        match = re.search(r"a-star(?:-small)?-(\d)(?:-(\d))?", class_attr)
        if match:
            whole = match.group(1)
            frac = match.group(2) or "0"
            try:
                return float(f"{whole}.{frac}")
            except ValueError:
                pass

    return None


def _parse_price(text):
    """'$79.99' -> 79.99. Returns None if the text doesn't look like a price."""
    cleaned = text.replace("$", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_rating(text):
    """'4.5 out of 5 stars' -> 4.5. Returns None if it can't be parsed."""
    parts = text.split()
    if not parts:
        return None
    try:
        return float(parts[0])
    except ValueError:
        return None
