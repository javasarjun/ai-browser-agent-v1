# main.py
# Entry point for the AI Browser Agent.
# Run this file to launch the browser and open a website.

from browser_controller import BrowserController


def main():
    # Create our browser controller (the object that controls the browser).
    agent = BrowserController()

    # Start the browser in visible mode and open a website.
    agent.start()
    agent.open_page("https://google.com")

    # Pause the program so the browser stays open.
    # The browser will only close after you press Enter in the terminal.
    input("Press Enter to close the browser...")

    # Cleanly shut everything down.
    agent.stop()


# This makes sure main() only runs when we execute this file directly
# (and not when it is imported by another file).
if __name__ == "__main__":
    main()
