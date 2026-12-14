"""Loads brand fact sheets and question banks, and resolves which providers have API keys."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUESTION_TYPES = {"branded", "category", "job-to-be-done"}
PROVIDER_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    # "perplexity": "PERPLEXITY_API_KEY",  # disabled for now: uncomment (and in providers.py) to enable
}


class ConfigError(ValueError):
    pass


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env reader (KEY=VALUE lines). Never overrides variables already set."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"File not found: {path}")
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a YAML mapping")
    return data


def load_brand(name: str, root: Path = ROOT) -> dict:
    brand = _load_yaml(root / "brands" / f"{name}.yaml")
    for key in ("brand", "aliases", "facts"):
        if key not in brand:
            raise ConfigError(f"brands/{name}.yaml is missing '{key}'")
    for fact in brand["facts"]:
        if "source" not in fact:
            raise ConfigError(f"fact '{fact.get('id')}' has no source URL")
    return brand


def load_questions(name: str, root: Path = ROOT) -> dict:
    data = _load_yaml(root / "questions" / f"{name}.yaml")
    questions = data.get("questions") or []
    if not questions:
        raise ConfigError(f"questions/{name}.yaml has no questions")
    for q in questions:
        if q.get("type") not in QUESTION_TYPES:
            raise ConfigError(f"question {q.get('id')} has invalid type {q.get('type')!r}")
    data.setdefault("dry_run_samples", [])
    return data


def resolve_providers(requested: list[str] | None = None, env: dict | None = None):
    """Return (available, skipped). A provider with no key is skipped, never fatal."""
    env = os.environ if env is None else env
    names = requested or list(PROVIDER_ENV)
    unknown = [n for n in names if n not in PROVIDER_ENV]
    if unknown:
        raise ConfigError(f"Unknown provider(s): {', '.join(unknown)}. Choose from {', '.join(PROVIDER_ENV)}")
    available, skipped = {}, []
    for name in names:
        key = env.get(PROVIDER_ENV[name], "").strip()
        if key:
            available[name] = key
        else:
            skipped.append({"provider": name, "reason": f"{PROVIDER_ENV[name]} not set"})
    return available, skipped
