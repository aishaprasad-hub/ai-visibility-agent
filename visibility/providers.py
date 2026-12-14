"""Provider clients (official APIs only). Every function returns the same shape:
{provider, model, question, answer_text, sources_cited, asked_at}.

Each question is a fresh single-turn request: no history, no system prompt.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

TIMEOUT = 60


class ProviderError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_transient(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status, int):
        return status in (408, 409, 429) or status >= 500
    name = type(exc).__name__.lower()
    return any(s in name for s in ("timeout", "connection", "urlerror"))


def _with_retry(fn):
    """Call fn(); retry exactly once on a transient error."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - provider SDKs raise many types
        if not _is_transient(exc):
            raise ProviderError(f"{type(exc).__name__}: {exc}") from exc
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        raise ProviderError(f"{type(exc).__name__} (after 1 retry): {exc}") from exc


def ask_openai(question: str, api_key: str) -> dict:
    from openai import OpenAI

    model = os.environ.get("OPENAI_MODEL", "gpt-4o")
    client = OpenAI(api_key=api_key, timeout=TIMEOUT, max_retries=0)

    def call():
        return client.responses.create(
            model=model, input=question, tools=[{"type": "web_search_preview"}]
        )

    resp = _with_retry(call)
    sources = []
    for item in getattr(resp, "output", []) or []:
        for part in getattr(item, "content", None) or []:
            for ann in getattr(part, "annotations", None) or []:
                url = getattr(ann, "url", None)
                if url and url not in sources:
                    sources.append(url)
    return {"provider": "openai", "model": model, "question": question,
            "answer_text": resp.output_text, "sources_cited": sources, "asked_at": _now()}


def ask_anthropic(question: str, api_key: str) -> dict:
    import anthropic

    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT, max_retries=0)

    def call():
        return client.messages.create(
            model=model, max_tokens=1024, messages=[{"role": "user", "content": question}]
        )

    resp = _with_retry(call)
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return {"provider": "anthropic", "model": model, "question": question,
            "answer_text": text, "sources_cited": [], "asked_at": _now()}


# --- Perplexity: disabled for now. Uncomment this function, the PROVIDERS entry below,
# --- and the entry in config.PROVIDER_ENV to enable it.
# def ask_perplexity(question: str, api_key: str) -> dict:
#     model = os.environ.get("PERPLEXITY_MODEL", "sonar")
#     body = json.dumps({"model": model, "messages": [{"role": "user", "content": question}]}).encode()
#     req = urllib.request.Request(
#         "https://api.perplexity.ai/chat/completions", data=body, method="POST",
#         headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
#     )
#
#     def call():
#         with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
#             return json.load(r)
#
#     data = _with_retry(call)
#     sources = list(data.get("citations") or [])
#     if not sources:
#         sources = [s["url"] for s in data.get("search_results") or [] if s.get("url")]
#     return {"provider": "perplexity", "model": data.get("model", model), "question": question,
#             "answer_text": data["choices"][0]["message"]["content"],
#             "sources_cited": sources, "asked_at": _now()}


PROVIDERS = {
    "openai": ask_openai,
    "anthropic": ask_anthropic,
    # "perplexity": ask_perplexity,
}
