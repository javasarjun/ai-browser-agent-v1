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
        self._page = None        # A single tab/page inside the browser.

    def start(self):
        """Launch a real, visible browser window."""
        # Start the Playwright engine.
        self._playwright = sync_playwright().start()

        # Launch Chromium. headless=False means we SEE the browser window.
        self._browser = self._playwright.chromium.launch(headless=False)

        # Open a new blank tab that we can navigate with.
        self._page = self._browser.new_page()

    def open_page(self, url):
        """Navigate the current tab to the given URL."""
        # goto() tells the browser to load the web page at this address.
        self._page.goto(url)

    def stop(self):
        """Close the browser and shut down Playwright cleanly."""
        # Close in reverse order of how we opened things.
        if self._browser is not None:
            self._browser.close()
        if self._playwright is not None:
            self._playwright.stop()
