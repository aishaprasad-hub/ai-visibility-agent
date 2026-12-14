# AI Visibility Alert Agent

When buyers ask ChatGPT or Claude "what's the best tool for X?", the answer shapes who gets shortlisted, and brands rarely know what those answers say. This agent asks a fixed bank of buyer questions through the official provider APIs, grades each answer with a deterministic rules-based grader (is the brand mentioned, where does it rank, what's the sentiment, which competitors appear, does any stated fact contradict a sourced fact sheet), stores every run over time, and alerts when something changes: the brand drops out of an answer, slips down the ranking, a new competitor shows up, or an answer states a wrong fact. The grader is plain, unit-tested Python rather than an LLM judge, so results are reproducible and comparable day to day. The demo brand is Profound; all data is public.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate   # Python 3.11+
pip install -r requirements.txt
cp .env.example .env    # add any API keys you have; providers without a key are skipped with a warning
```

Keys: OpenAI and Anthropic (Perplexity support is written but disabled for now; links in [.env.example](.env.example)). `SLACK_WEBHOOK_URL` is optional.

## Run

```bash
python -m visibility run --brand profound --dry-run            # no keys needed: hand-written SAMPLE answers
python -m visibility run --brand profound                      # all providers with keys
python -m visibility run --brand profound --providers openai,anthropic   # (the default for now)
python -m visibility report                                    # rebuild scorecard + alerts from stored results
pytest                                                         # 28 tests, no network
```

Output goes to `results/<date>/` (`run-HHMM.json`, `alerts.md`, `scorecard.md`), plus an append-only `results/results.csv` (schema version in its first line) and `results/baseline.json` (the most recent completed run, which the next run is compared against).

**Cost:** a full run is 6 questions x 2 providers = 12 API calls, roughly $0.05 to $0.30 in total (my estimate; check current provider pricing). Use `--providers` to run a subset.

## What the scorecard looks like

This is real output from `--dry-run`, which uses two hand-written sample answers (one intentionally contains wrong facts). No live provider was queried.

> # AI Visibility Scorecard — Profound
> Run `2026-12-09-1916` · 2 answers · providers: sample
> 
> > **DRY RUN — SAMPLE DATA.** Hand-written sample answers; no live providers were queried.
> 
> - **Mention rate:** 100% (2/2 answers name Profound)
> - **Average position:** 1.5 (over 2 ranked answer(s))
> - **Accuracy issues:** 4 contradicting the fact sheet; 2 pricing claim(s) unverified — check live
>   - sample: "founded in 2022" (expected: Founded August 2024 in New York City)
>   - sample: "founded in 2022 by Jane Smith" (expected: Founders are James Cadwallader (CEO) and Dylan Babbs (CTO))
>   - sample: "based in Austin" (expected: Headquartered in New York City)
>   - sample: "$100M Series D" (expected: $180M Series D at a $1.8B valuation on September 15, 2026 (Sequoia, Kleiner Perkins))
> - **Competitors seen:** Scrunch (2), Otterly.AI (1), Peec AI (1)
> - **Sources cited most:** example.com (2)
> 
> ## Recommended fixes
> 1. Fix a wrong fact: sample said "founded in 2022". Publish the correct fact (Founded August 2024 in New York City) in a crawlable 'About' / press page with schema markup.
> 2. Publish a comparison page: "Profound vs Scrunch" (Scrunch appears in 2 answer(s)).
> 3. Add a missing fact to the site: answers omit "Serves 1,000+ enterprise brands; customers include Walmart, Target, Comcast, Estee Lauder, Ramp, MongoDB, Figma".

## How it works

`providers.py` (fresh single-turn request per question, 60s timeout, one retry, missing key = skip) → `grader.py` (pure functions) → `store.py` (JSON + CSV + baseline) → `alerter.py` (diff vs baseline; optional Slack) → `scorecard.py`. Brand facts live in [brands/profound.yaml](brands/profound.yaml) with a source URL per fact. Pricing is deliberately not hardcoded: any pricing claim is flagged "unverified — check live".

A GitHub Actions workflow ([daily-run.yml](.github/workflows/daily-run.yml)) runs daily at 6 AM ET and commits results back. Add repo secrets `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` (and optionally `SLACK_WEBHOOK_URL`); missing ones produce a warning, not a failure.

## Known limitations

- The grader is heuristic: competitor discovery from list titles can produce noise, and a wrong-fact check only catches contradictions its regexes cover.
- Live provider calls are not covered by tests (by design) and have not yet been exercised against real APIs.

## Roadmap

- Grow the question bank from 6 to 25 questions
- Enable Perplexity (code is written, commented out) and add a 4th provider (e.g. Gemini)
- Scheduled runs with trend charts over `results.csv`
