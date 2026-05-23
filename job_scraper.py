# job_scraper.py
# This module reads a RemoteOK job-listing page that is already open in
# Playwright, pulls out the fields we care about (title, company, location),
# and returns them as a plain Python list of dictionaries.
#
# Keeping the scraping logic in its own file means:
#   - main.py stays short and readable.
#   - browser_controller.py only worries about the browser.
#   - We can swap in a different site later without rewriting everything.


def extract_jobs(page):
    """Extract jobs from a RemoteOK page object.

    Args:
        page: A Playwright Page that has already loaded the jobs URL.

    Returns:
        A list of dicts like:
            [{"title": "...", "company": "...", "location": "..."}, ...]
    """
    # RemoteOK renders the job list with JavaScript, so the rows may not
    # exist yet immediately after the URL loads. wait_for_selector pauses
    # until at least one matching element appears — up to 15 seconds.
    # If it times out we just return [] so the caller can handle it.
    try:
        page.wait_for_selector("tr.job", timeout=15000)
    except Exception:
        return []

    # Scroll to the bottom once to trigger any lazy-loaded rows. RemoteOK
    # loads more jobs as you scroll, so this gives us a fuller list.
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1500)  # small pause for new rows to render

    # On RemoteOK, every job is rendered as a table row with class "job".
    # query_selector_all() returns ONE element handle per matching row.
    job_rows = page.query_selector_all("tr.job")

    # We'll collect each job into this list, one dictionary at a time.
    jobs = []

    for row in job_rows:
        # Pull out each field. _text() is a small helper (below) that returns
        # the trimmed text of a child element, or "" if the element is missing.
        title = _text(row, 'h2[itemprop="title"]')
        company = _text(row, 'h3[itemprop="name"]')
        location = _text(row, ".location")

        # Some rows on the page are ads/separators with no title — skip those.
        if not title:
            continue

        jobs.append({
            "title": title,
            "company": company,
            "location": location,
        })

    return jobs


def _text(parent, selector):
    """Return the trimmed text of `selector` inside `parent`, or '' if missing.

    The leading underscore is a Python convention meaning "helper for this
    file only" — you don't need to call this from main.py.
    """
    element = parent.query_selector(selector)
    if element is None:
        return ""
    # inner_text() gives the visible text the user would see.
    return element.inner_text().strip()
