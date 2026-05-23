# AI Browser Agent

A beginner-friendly foundation for an AI browser agent built with [Playwright](https://playwright.dev/python/).

This first version launches a real browser, opens Google, and waits for you
to press Enter before closing.

## Project structure

```
ai-browser-agent/
├── main.py                # Entry point: starts the agent
├── browser_controller.py  # Controls the browser using Playwright
├── requirements.txt       # Python dependencies
└── README.md              # This file
```

## Setup

1. (Recommended) Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate      # On Windows: venv\Scripts\activate
   ```

2. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Download the browser binaries Playwright needs (run once):
   ```bash
   playwright install
   ```

## Run

```bash
python main.py
```

A browser window will open and navigate to Google. Press **Enter** in the
terminal to close the browser.
