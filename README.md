# AI Browser Agent

A beginner-friendly agentic workflow that combines an **LLM** (OpenAI) with a
**real browser** (Playwright) to do product research.

You give it a natural-language request like:

> *"Find me three top-rated wireless earbuds under $80"*

…and it:

1. Asks the LLM what you actually want (search query, budget, count).
2. Opens Amazon in a visible browser window and runs the search.
3. Reads product cards (name, price, rating).
4. Filters by budget and sorts by rating.
5. Asks the LLM for one-line pros and cons of each finalist.
6. Prints a clean table in the terminal.

## Architecture

| Layer       | Job                                          | File                       |
| ----------- | -------------------------------------------- | -------------------------- |
| LLM         | Understands intent, writes pros/cons         | [llm_client.py](llm_client.py) |
| Browser     | Navigates and reads pages                    | [browser_controller.py](browser_controller.py), [amazon_scraper.py](amazon_scraper.py) |
| Coordinator | Glues the workflow together                  | [main.py](main.py)         |

A leftover [job_scraper.py](job_scraper.py) from an earlier RemoteOK exercise
is kept as a reference example — it is not used by the shopping workflow.

## Setup

1. (Recommended) Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install            # one-time browser download
   ```

3. Set your OpenAI key:
   ```bash
   cp .env.example .env
   # then edit .env and paste in your real key
   ```

## Run

```bash
python main.py
```

Edit the `USER_REQUEST` string at the top of [main.py](main.py) to try a
different shopping query — nothing else needs to change.

## Safety policy

This agent is **read-only**. It will not:

- log in to any account,
- click "Add to Cart" or any checkout button,
- bypass or attempt to solve CAPTCHAs.

If Amazon serves a bot-check page, [amazon_scraper.py](amazon_scraper.py)
detects it and the run stops with a clear message.
