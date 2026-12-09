"""Persistence: per-run JSON, an append-only CSV, and a baseline file.

CSV schema is versioned in the first line (`# schema_version: N`). Never change the
columns without bumping SCHEMA_VERSION; appending to a file with a different version fails loudly.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .config import ROOT

SCHEMA_VERSION = 1
CSV_COLUMNS = ["run_id", "asked_at", "provider", "model", "question", "question_type", "brand_mentioned",
               "position", "sentiment", "accuracy_issues", "competitors_named", "sources_cited"]


class StoreError(RuntimeError):
    pass


def results_dir(root: Path = ROOT) -> Path:
    return root / "results"


def run_path(run: dict, root: Path = ROOT) -> Path:
    """results/<YYYY-MM-DD>/run-<HHMM>.json (suffix -2, -3... if two runs share a minute)."""
    day, hhmm = run["started_at"][:10], run["started_at"][11:16].replace(":", "")
    folder = results_dir(root) / day
    path, n = folder / f"run-{hhmm}.json", 2
    while path.exists():
        path, n = folder / f"run-{hhmm}-{n}.json", n + 1
    return path


def write_run(run: dict, root: Path = ROOT) -> Path:
    path = run_path(run, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n")
    run["path"] = str(path.relative_to(root))
    return path


def _csv_row(rec: dict) -> dict:
    g = rec["grade"]
    wrong = [w["quoted"] for w in g["accuracy"]["wrong"]]
    return {
        "run_id": rec["run_id"], "asked_at": rec["asked_at"], "provider": rec["provider"],
        "model": rec["model"], "question": rec["question"], "question_type": rec["question_type"],
        "brand_mentioned": "yes" if g["brand_mentioned"] else "no", "position": g["position"],
        "sentiment": g["sentiment"], "accuracy_issues": " | ".join(wrong),
        "competitors_named": "; ".join(g["competitors_named"]), "sources_cited": " ".join(g["sources_cited"]),
    }


def append_csv(records: list[dict], root: Path = ROOT) -> Path:
    path = results_dir(root) / "results.csv"
    header = f"# schema_version: {SCHEMA_VERSION}"
    if path.exists():
        first = path.read_text().splitlines()[0] if path.stat().st_size else ""
        if first != header:
            raise StoreError(f"{path} has header {first!r}, expected {header!r}. Migrate it before appending.")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as f:
            f.write(header + "\n")
            csv.DictWriter(f, CSV_COLUMNS).writeheader()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, CSV_COLUMNS)
        for rec in records:
            w.writerow(_csv_row(rec))
    return path


def load_baseline(root: Path = ROOT) -> dict | None:
    path = results_dir(root) / "baseline.json"
    return json.loads(path.read_text()) if path.exists() else None


def save_baseline(run: dict, root: Path = ROOT) -> bool:
    """Baseline = most recent completed run. A dry run never replaces a live baseline."""
    existing = load_baseline(root)
    if run.get("dry_run") and existing and not existing.get("dry_run"):
        return False
    path = results_dir(root) / "baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n")
    return True


def list_runs(root: Path = ROOT) -> list[dict]:
    runs = []
    for p in results_dir(root).glob("*/run-*.json"):
        run = json.loads(p.read_text())
        run["path"] = str(p.relative_to(root))
        runs.append(run)
    return sorted(runs, key=lambda r: r["started_at"])


def latest_and_previous(root: Path = ROOT) -> tuple[dict | None, dict | None]:
    """Latest stored run and the run before it (same dry_run mode), for `report`."""
    runs = list_runs(root)
    if not runs:
        return None, None
    latest = runs[-1]
    earlier = [r for r in runs[:-1] if bool(r.get("dry_run")) == bool(latest.get("dry_run"))]
    return latest, (earlier[-1] if earlier else None)
