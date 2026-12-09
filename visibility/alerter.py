"""Diffs the latest run against the baseline and emits alerts. Pure logic + optional Slack POST."""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

DROP_PLACES = 2


def _key(rec: dict) -> tuple[str, str]:
    return rec["question"], rec["provider"]


def _pos_value(grade: dict) -> int | None:
    """1..N for a ranked mention, 4 for mentioned-unranked, None if not shown."""
    if not grade["brand_mentioned"]:
        return None
    return grade["rank"] or 4


def _alert(kind: str, rec: dict, before, after, message: str) -> dict:
    return {"type": kind, "question": rec["question"], "provider": rec["provider"],
            "before": before, "after": after, "message": message}


def evaluate(latest: dict, baseline: dict | None) -> list[dict]:
    alerts: list[dict] = []
    before_by_key = {_key(r): r for r in (baseline or {}).get("records", [])}
    for rec in latest["records"]:
        g = rec["grade"]
        for w in g["accuracy"]["wrong"]:  # needs no baseline: contradicts the fact sheet
            alerts.append(_alert("accuracy", rec, w["claim"], w["quoted"],
                                 f"Answer contradicts the fact sheet: \"{w['quoted']}\" (expected: {w['claim']})"))
        prev = before_by_key.get(_key(rec))
        if not prev:
            continue
        pg = prev["grade"]
        if pg["brand_mentioned"] and not g["brand_mentioned"]:
            alerts.append(_alert("mention_lost", rec, pg["position"], "not-shown", "Brand was mentioned, now not shown"))
        before, after = _pos_value(pg), _pos_value(g)
        if before and after and before <= 3 and (after > 3 or after - before >= DROP_PLACES):
            alerts.append(_alert("position_drop", rec, pg["position"], g["position"],
                                 f"Position dropped from {pg['position']} to {g['position']}"))
        for comp in g["competitors_named"]:
            if comp not in pg["competitors_named"]:
                alerts.append(_alert("new_competitor", rec, "(not present)", comp, f"New competitor named: {comp}"))
        if pg["sentiment"] in ("positive", "neutral") and g["sentiment"] == "negative":
            alerts.append(_alert("sentiment_flip", rec, pg["sentiment"], "negative", "Sentiment flipped to negative"))
    return alerts


def one_line(a: dict) -> str:
    return f"[{a['type']}] {a['provider']} | {a['question']} | {a['before']} -> {a['after']}"


def format_markdown(alerts: list[dict], run: dict, baseline: dict | None) -> str:
    head = f"# Alerts — run {run['run_id']}\n\n"
    if run.get("dry_run"):
        head += "> DRY RUN: sample answers, no live providers were queried.\n\n"
    head += f"Compared against baseline: {baseline['run_id'] if baseline else 'none (first run)'}\n\n"
    if not alerts:
        return head + "No alerts.\n"
    rows = ["| Type | Provider | Question | Before | After |", "|---|---|---|---|---|"]
    for a in alerts:
        rows.append(f"| {a['type']} | {a['provider']} | {a['question']} | {a['before']} | {a['after']} |")
    return head + f"{len(alerts)} alert(s)\n\n" + "\n".join(rows) + "\n"


def write_alerts(alerts: list[dict], run: dict, baseline: dict | None, root: Path) -> Path:
    path = root / "results" / run["started_at"][:10] / "alerts.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_markdown(alerts, run, baseline))
    return path


def notify_slack(alerts: list[dict]) -> None:
    """POST one line per alert if SLACK_WEBHOOK_URL is set; otherwise do nothing."""
    url = os.environ.get("SLACK_WEBHOOK_URL", "").strip()
    if not url:
        return
    for a in alerts:
        req = urllib.request.Request(url, data=json.dumps({"text": one_line(a)}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=15).close()
        except Exception as exc:  # noqa: BLE001 - alert delivery must never crash a run
            print(f"WARNING: Slack post failed: {exc}")
