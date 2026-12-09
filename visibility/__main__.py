"""CLI: `python -m visibility run|report`."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

from . import alerter, config, grader, providers, scorecard, store


def warn(msg: str) -> None:
    print(f"WARNING: {msg}")
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning::{msg}")


def _record(base: dict, q: dict, run_id: str, brand: dict) -> dict:
    return {**base, "run_id": run_id, "question_id": q["id"], "question_type": q["type"],
            "grade": grader.grade(base["answer_text"], brand, base["sources_cited"])}


def collect_dry_run(questions: dict, run_id: str, brand: dict) -> list[dict]:
    by_id = {q["id"]: q for q in questions["questions"]}
    records = []
    for s in questions["dry_run_samples"]:
        q = by_id[s["question_id"]]
        base = {"provider": s["provider"], "model": s["model"], "question": q["text"],
                "answer_text": s["answer_text"].strip(), "sources_cited": s["sources_cited"],
                "asked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sample": True}
        records.append(_record(base, q, run_id, brand))
    return records


def collect_live(questions: dict, keys: dict, run_id: str, brand: dict, errors: list) -> list[dict]:
    records = []
    for q in questions["questions"]:
        for name, key in keys.items():
            try:
                base = providers.PROVIDERS[name](q["text"], key)
            except providers.ProviderError as exc:
                warn(f"{name} failed on {q['id']}: {exc}")
                errors.append({"provider": name, "question_id": q["id"], "error": str(exc)})
                continue
            records.append(_record(base, q, run_id, brand))
            print(f"  asked {name}: {q['text'][:60]}")
    return records


def cmd_run(args) -> int:
    config.load_dotenv()
    brand, questions = config.load_brand(args.brand), config.load_questions(args.brand)
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y-%m-%d-%H%M")
    errors: list[dict] = []
    if args.dry_run:
        print("DRY RUN: using hand-written SAMPLE answers. No live providers were queried.")
        keys, skipped = {}, []
        records = collect_dry_run(questions, run_id, brand)
    else:
        requested = args.providers.split(",") if args.providers else None
        keys, skipped = config.resolve_providers(requested)
        for s in skipped:
            warn(f"skipping {s['provider']}: {s['reason']}")
        if not keys:
            warn("no provider keys configured; nothing was asked. Add keys to .env or use --dry-run.")
            return 0
        records = collect_live(questions, keys, run_id, brand, errors)
    if not records:
        warn("no answers collected; nothing to store.")
        return 0

    run = {"run_id": run_id, "started_at": now.isoformat(timespec="seconds"), "brand": brand["brand"],
           "dry_run": bool(args.dry_run), "skipped_providers": skipped, "errors": errors, "records": records}
    baseline = store.load_baseline()
    store.write_run(run)
    store.append_csv(records)
    emit_outputs(run, baseline, brand, notify=True)
    if not store.save_baseline(run):
        print("Baseline kept: a dry run never replaces a live baseline.")
    return 0


def emit_outputs(run: dict, baseline: dict | None, brand: dict, notify: bool) -> None:
    alerts = alerter.evaluate(run, baseline)
    apath = alerter.write_alerts(alerts, run, baseline, config.ROOT)
    spath = scorecard.write(run, brand, config.ROOT)
    print(f"\n{len(alerts)} alert(s):" if alerts else "\nNo alerts.")
    for a in alerts:
        print("  " + alerter.one_line(a))
    if notify:
        alerter.notify_slack(alerts)
    print(f"\nAlerts:    {apath.relative_to(config.ROOT)}\nScorecard: {spath.relative_to(config.ROOT)}\n")
    print(spath.read_text())


def cmd_report(args) -> int:
    brand = config.load_brand(args.brand)
    latest, previous = store.latest_and_previous()
    if not latest:
        warn("no stored runs found; run `python -m visibility run` first.")
        return 0
    print(f"Regenerating from stored run {latest['run_id']} (no providers queried).")
    emit_outputs(latest, previous, brand, notify=False)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m visibility", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="ask questions, grade, store, alert, scorecard")
    r.add_argument("--brand", default="profound")
    r.add_argument("--providers", help="comma-separated subset: openai,anthropic,perplexity")
    r.add_argument("--dry-run", action="store_true", help="use hand-written sample answers; no API calls")
    r.set_defaults(fn=cmd_run)
    rp = sub.add_parser("report", help="regenerate scorecard and alerts from stored results")
    rp.add_argument("--brand", default="profound")
    rp.set_defaults(fn=cmd_report)
    try:
        return args_fn(p.parse_args(argv))
    except (config.ConfigError, store.StoreError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def args_fn(args) -> int:
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
