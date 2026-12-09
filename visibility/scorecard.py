"""Renders the one-page markdown scorecard for a run."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from urllib.parse import urlparse


def _domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.") or url


def recommendations(run: dict, brand: dict) -> list[str]:
    """Exactly three fixes, highest-impact first, padded with evergreen defaults."""
    recs: list[str] = []
    recs_records = run["records"]
    wrong = [(r, w) for r in recs_records for w in r["grade"]["accuracy"]["wrong"]]
    for r, w in wrong[:1]:
        recs.append(f"Fix a wrong fact: {r['provider']} said \"{w['quoted']}\". Publish the correct fact "
                    f"({w['claim']}) in a crawlable 'About' / press page with schema markup.")
    misses = [r for r in recs_records if r["question_type"] != "branded" and not r["grade"]["brand_mentioned"]]
    for r in misses[:1]:
        recs.append(f"Win a 'best of' list: {r['provider']} does not name {brand['brand']} for "
                    f"\"{r['question']}\". Target the lists it cites for that query.")
    comps = Counter(c for r in recs_records for c in r["grade"]["competitors_named"])
    if comps:
        top = comps.most_common(1)[0][0]
        recs.append(f"Publish a comparison page: \"{brand['brand']} vs {top}\" "
                    f"({top} appears in {comps[top]} answer(s)).")
    omitted = Counter(o["claim"] for r in recs_records for o in r["grade"]["accuracy"]["omitted"])
    if omitted:
        claim = omitted.most_common(1)[0][0]
        recs.append(f"Add a missing fact to the site: answers omit \"{claim}\".")
    defaults = [
        f"Add a pricing page summary that is easy to quote (pricing is flagged unverified until verified live).",
        f"Add an FAQ answering 'What is {brand['brand']}?' in one quotable paragraph.",
        f"Earn citations from third-party review sites that AI answers already cite.",
    ]
    return (recs + defaults)[:3]


def render(run: dict, brand: dict) -> str:
    recs_ = run["records"]
    mentioned = [r for r in recs_ if r["grade"]["brand_mentioned"]]
    ranks = [r["grade"]["rank"] for r in mentioned if r["grade"]["rank"]]
    wrong = [(r, w) for r in recs_ for w in r["grade"]["accuracy"]["wrong"]]
    unverified = sum(len(r["grade"]["accuracy"]["unverified"]) for r in recs_)
    comps = Counter(c for r in recs_ for c in r["grade"]["competitors_named"])
    sources = Counter(_domain(u) for r in recs_ for u in r["grade"]["sources_cited"])
    rate = 100 * len(mentioned) / len(recs_) if recs_ else 0
    avg = f"{sum(ranks) / len(ranks):.1f} (over {len(ranks)} ranked answer(s))" if ranks else "n/a (no ranked answers)"

    out = [f"# AI Visibility Scorecard — {brand['brand']}",
           f"Run `{run['run_id']}` · {len(recs_)} answers · providers: {', '.join(sorted({r['provider'] for r in recs_})) or 'none'}", ""]
    if run.get("dry_run"):
        out += ["> **DRY RUN — SAMPLE DATA.** Hand-written sample answers; no live providers were queried.", ""]
    out += [f"- **Mention rate:** {rate:.0f}% ({len(mentioned)}/{len(recs_)} answers name {brand['brand']})",
            f"- **Average position:** {avg}",
            f"- **Accuracy issues:** {len(wrong)} contradicting the fact sheet; {unverified} pricing claim(s) unverified — check live"]
    for r, w in wrong:
        out.append(f"  - {r['provider']}: \"{w['quoted']}\" (expected: {w['claim']})")
    out += [f"- **Competitors seen:** " + (", ".join(f"{c} ({n})" for c, n in comps.most_common()) or "none"),
            f"- **Sources cited most:** " + (", ".join(f"{d} ({n})" for d, n in sources.most_common(5)) or "none"),
            "", "## Recommended fixes"]
    out += [f"{i}. {t}" for i, t in enumerate(recommendations(run, brand), 1)]
    if run.get("skipped_providers"):
        out += ["", "_Skipped: " + "; ".join(f"{s['provider']} ({s['reason']})" for s in run["skipped_providers"]) + "_"]
    return "\n".join(out) + "\n"


def write(run: dict, brand: dict, root: Path) -> Path:
    path = root / "results" / run["started_at"][:10] / "scorecard.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(run, brand))
    return path
