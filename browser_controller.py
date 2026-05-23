# browser_controller.py
# This file contains a simple class that controls the browser using Playwright.
# Keeping the browser logic here keeps main.py clean and easy to read.

from playwright.sync_api import sync_playwright


class BrowserController:
    """A small wrapper around Playwright that controls a single browser."""

    def __init__(self):
        # These will hold our Playwright objects once the browser starts.
        # We set them to None for now so we know nothing is running yet.
        self._playwright = None  # The Playwright engine.
        self._browser = None     # The browser application (e.g. Chromium).
        self._context = None     # A browser "context" = an isolated session.
        self.page = None         # The current tab — public so other modules
                                 # (like job_scraper.py) can read from it.

    def start(self):
        """Launch a real, visible browser window."""
        # Start the Playwright engine.
        self._playwright = sync_playwright().start()

        # Launch Chromium. headless=False means we SEE the browser window.
        self._browser = self._playwright.chromium.launch(headless=False)

        # Create a browser context that looks more like a real user.
        # Many sites (including RemoteOK via Cloudflare) check the
        # User-Agent string and viewport to filter out obvious bots.
        self._context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
        )

        # Open a new tab inside that context.
        self.page = self._context.new_page()

    def open_page(self, url):
        """Navigate the current tab to the given URL and wait for it to load."""
        # goto() tells the browser to load the web page at this address.
        # wait_until="networkidle" waits until there are no network
        # requests for ~500ms — useful for JS-rendered pages where the
        # job rows only appear after a background fetch.
        self.page.goto(url, wait_until="networkidle", timeout=30000)

    def stop(self):
        """Close the browser and shut down Playwright cleanly."""
        # Close in reverse order of how we opened things.
        if self._context is not None:
            self._context.close()
        if self._browser is not None:
            self._browser.close()
        if self._playwright is not None:
            self._playwright.stop()
