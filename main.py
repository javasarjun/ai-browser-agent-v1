# main.py
# Entry point for the AI Browser Agent.
#
# Workflow:
#   1. Launch a visible browser.
#   2. Open the RemoteOK developer-jobs page.
#   3. Extract title / company / location for every job on the page.
#   4. Save the results to jobs.csv using pandas.
#   5. Close the browser.

import pandas as pd

from browser_controller import BrowserController
from job_scraper import extract_jobs


# The page we want to scrape. Kept as a constant at the top so it's easy
# to change later without hunting through the code.
JOBS_URL = "https://remoteok.com/remote-dev-jobs"

# File we'll write the results to.
OUTPUT_CSV = "jobs.csv"


def save_to_csv(jobs, path):
    """Save a list of job dicts to a CSV file using pandas."""
    # pandas.DataFrame turns a list of dicts into a table where each dict
    # key becomes a column. This is the simplest way to go from Python
    # data to a CSV file.
    df = pd.DataFrame(jobs)

    # index=False keeps pandas from adding an extra unnamed row-number column.
    df.to_csv(path, index=False)


def main():
    # Step 1: create and start the browser.
    agent = BrowserController()
    agent.start()

    try:
        # Step 2: navigate to the jobs page.
        agent.open_page(JOBS_URL)

        # Step 3: extract the jobs from the page that's currently loaded.
        # We pass the Playwright `page` object into the scraper so it can
        # read elements directly.
        jobs = extract_jobs(agent.page)
        print(f"Found {len(jobs)} jobs.")

        # If we got nothing, save a screenshot + the HTML so you can SEE
        # what the browser actually rendered (often a Cloudflare challenge
        # or a cookie banner blocking the list).
        if not jobs:
            agent.page.screenshot(path="debug.png", full_page=True)
            with open("debug.html", "w", encoding="utf-8") as f:
                f.write(agent.page.content())
            print("No jobs found — saved debug.png and debug.html to inspect.")

        # Step 4: save the results to a CSV file.
        save_to_csv(jobs, OUTPUT_CSV)
        print(f"Saved results to {OUTPUT_CSV}")

    finally:
        # Step 5: always close the browser, even if something above failed.
        agent.stop()


if __name__ == "__main__":
    main()
