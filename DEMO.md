# 2-minute demo

Setup once: `source .venv/bin/activate`. No API keys needed for this demo.

**0:00 — The problem (say):** "Buyers ask AI assistants who to shortlist. I built an agent that asks those questions daily, grades the answers, and alerts me when my brand's visibility changes. Test brand: Profound."

**0:15 — Run it:**
```bash
python -m visibility run --brand profound --dry-run
```
Say while it runs: "Dry-run mode uses two hand-written, clearly labeled sample answers, so there's no API spend. With keys, the same command asks ChatGPT, Claude, and Perplexity. Grading is deterministic Python, not an LLM judge, so results are reproducible."

**0:45 — Read the scorecard (point at the output):** mention rate, average position, the competitors seen, and the accuracy issues: "It caught that the sample answer says founded in 2022 and a $100M Series D. The fact sheet says August 2024 and $180M, each with a source URL. Pricing claims are flagged 'unverified — check live', never graded right or wrong, because public pages disagree."

**1:15 — Show change detection:**
```bash
python -m visibility report
cat results/$(ls results | grep 20 | tail -1)/alerts.md
```
Say: "Each run is compared to the previous one per question and provider. Alerts fire on lost mentions, position drops of 2+ or leaving the top 3, new competitors, wrong facts, and sentiment flips. Optional Slack webhook."

**1:40 — Close:** "Daily GitHub Action commits results, the CSV is versioned for trend analysis, and 28 tests cover the grader, alert rules, and config. Next: 25 questions and a 4th provider."
