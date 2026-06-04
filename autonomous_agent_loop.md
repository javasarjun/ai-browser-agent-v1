# Autonomous Agent Loop — Mental Model & Speaker Notes

Companion notes for [autonomous_agent_loop.py](autonomous_agent_loop.py).

---

## Mental Model

A fixed workflow says "do A, then B, then C." This file does something different: the loop knows **what's allowed** but not **what's next**. The LLM picks the next move each turn based on what it sees.

### Three roles, one loop

```
  ┌─────────────────────────────────────────────┐
  │                                             │
  │   OBSERVE  →  THINK  →  ACT  →  REMEMBER    │
  │   (Python)   (LLM)   (Playwright) (Python)  │
  │                                             │
  └─────────────────────────────────────────────┘
                       ↑                ↓
                       └────── repeat ──┘
```

- **Python** is the referee. It runs the loop, validates every move, and enforces guardrails.
- **LLM** is the policy. Given a snapshot of the world, it picks one action from a tiny allowed set.
- **Playwright** is the hands. It only does what the referee tells it to.
- **Memory** is the agent's notebook. It carries state across turns so later decisions can use earlier facts.

### Why the action space is tiny

The action space is intentionally small (`extract_books`, `click_next_page`, `finish`). That's the whole safety story — the LLM can't ask for "log in" or "click that button" because those words have no meaning in this system.

### When the loop ends

The loop ends when **any one** of these is true:

1. LLM says `finish`
2. No next page exists
3. `MAX_PAGES = 3` reached
4. `MAX_STEPS = 6` reached
5. LLM returns something invalid (we stop rather than guess)

---

## Speaker Notes — methods called from `main`

### `load_dotenv()` + `OpenAI(api_key=...)`
[autonomous_agent_loop.py:195-202](autonomous_agent_loop.py#L195-L202)

> Before we touch the browser or the model, we load the API key from `.env` and build the OpenAI client. We fail fast here — if the key is missing we never spend time launching a browser.

### `memory = {...}`
[autonomous_agent_loop.py:205-212](autonomous_agent_loop.py#L205-L212)

> This dict is the agent's brain. Five fields: which page we're on, the URLs we've visited, the best book we've seen so far, the books we just extracted, and how many steps we've taken. Everything the loop needs to make good decisions lives here — nowhere else.

### `BrowserController().start()` + `agent.open_page(START_URL)`
[autonomous_agent_loop.py:214-217](autonomous_agent_loop.py#L214-L217)

> We reuse the same browser wrapper from lecture 07. It launches Chromium with a realistic user-agent and viewport. The agent's first move isn't a decision — Python just opens the catalog. The LLM only gets a vote once we're standing on a page.

### `build_observation(page, memory)` — *the OBSERVE step*
[autonomous_agent_loop.py:120-148](autonomous_agent_loop.py#L120-L148)

> This is the agent's senses. It produces a small JSON object: the current URL, the page number, whether this page has already been extracted, how many pages we've covered, and a one-line summary of the best book so far. We keep it small on purpose — the LLM is better at choosing one action from a clean snapshot than wading through a wall of HTML.

### `decide_next_action(client, observation)` — *the THINK step*
[autonomous_agent_loop.py:153-194](autonomous_agent_loop.py#L153-L194)

> This is the only call to the LLM in the whole file. The system prompt does two things: it lists the three allowed actions, and it gives an explicit decision tree based on the observation fields. We force JSON output so we can parse the reply without regex. The LLM returns one action plus a short reason — we print the reason later so a human can audit what the agent was thinking.

### `is_valid_action(decision)` — *the GUARDRAIL*
[autonomous_agent_loop.py:197-201](autonomous_agent_loop.py#L197-L201)

> Before we hand anything to Playwright, we check that the LLM's reply is one of the three names we allow. If the model hallucinates `'click_buy_button'` or returns malformed JSON, we stop the loop. We never try to repair a bad action — that's how prompt-injected agents end up doing things they shouldn't.

### `extract_books(page)` — *the ACT step (read)*
[autonomous_agent_loop.py:42-79](autonomous_agent_loop.py#L42-L79)

> This is the only function that knows the shape of books.toscrape.com. It walks every `article.product_pod`, pulls the title, parses the price text (`£51.77` → `51.77`), translates the rating CSS class (`star-rating Five` → `5`), and resolves the relative href into an absolute URL. The output is plain Python dicts — no Playwright objects leak out, which keeps the rest of the code testable.

### `update_best(memory, books)` — *the REMEMBER step*
[autonomous_agent_loop.py:109-117](autonomous_agent_loop.py#L109-L117)

> After every extraction, we filter to 5-star books, pick the cheapest, and overwrite `best_book` only if it beats the current champion. This is the actual goal logic — everything else is plumbing.

### `click_next_page(page)` — *the ACT step (navigate)*
[autonomous_agent_loop.py:82-102](autonomous_agent_loop.py#L82-L102)

> The only navigation the agent can do. We check for the `li.next a` element first; if it's missing we return False and the loop stops cleanly. We `wait_for_load_state('networkidle')` so the next iteration's `extract_books` doesn't race the page load.

### `print_step(...)`
[autonomous_agent_loop.py:208-222](autonomous_agent_loop.py#L208-L222)

> One block per turn so you can read the run top-to-bottom. Crucially, we print the LLM's reason, not just its action — that's how you debug why the agent finished early or chose to navigate.

### `print_final_report(memory)`
[autonomous_agent_loop.py:225-237](autonomous_agent_loop.py#L225-L237)

> The actual deliverable: title, price, rating, URL of the cheapest 5-star book. If `best_book` is still `None`, we say so honestly instead of inventing an answer.

### `agent.stop()` in `finally`
[autonomous_agent_loop.py:294-295](autonomous_agent_loop.py#L294-L295)

> The browser is an external resource. Wrapping the whole loop in `try / finally` means we always close it — even if Playwright throws, even if the LLM call fails, even if a guardrail trips.

---

## One-slide Takeaway

> An autonomous agent isn't a model doing magic. It's a **referee (Python)**, a **policy (LLM)**, and a **pair of hands (Playwright)** taking turns inside a small, validated action space — with a notebook (memory) carried between turns.
