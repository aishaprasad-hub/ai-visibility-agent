"""Deterministic, rules-based grader. Pure functions, no network calls, no LLM judge."""
from __future__ import annotations

import re

POSITION_LABELS = {1: "1st", 2: "2nd", 3: "3rd"}
NOT_BRAND_FOLLOWERS = r"(?!\s+(?:impact|effect|insight|insights|change|changes|shift|implications|difference|understanding|way|ways))"
LIST_LINE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:(\d{1,2})[.)]|[-*•])\s+(.*)$")
TITLE_SPLIT = re.compile(r"\s[–—-]\s|:")
URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
TITLE_STOPWORDS = {
    "key", "features", "pricing", "best", "how", "why", "what", "step", "tips", "use", "track",
    "monitor", "conclusion", "summary", "overview", "choose", "consider", "benefits", "pros", "cons",
    "check", "create", "optimize", "improve", "build", "add", "test", "measure", "the", "your",
}
POSITIVE = {"strong", "reliable", "leading", "leader", "best", "excellent", "powerful", "comprehensive",
            "robust", "popular", "recommended", "top", "trusted", "innovative", "enterprise-grade", "praised"}
NEGATIVE = {"poor", "weak", "expensive", "overpriced", "lacking", "unreliable", "complaints", "drawback",
            "downside", "limited", "confusing", "buggy", "avoid", "disappointing", "outdated", "not recommended"}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def brand_pattern(brand: dict) -> re.Pattern:
    names = "|".join(re.escape(a) for a in sorted(brand["aliases"], key=len, reverse=True))
    return re.compile(rf"(?<![\w.])(?:{names})(?![\w]){NOT_BRAND_FOLLOWERS}")


def brand_mentioned(answer: str, brand: dict) -> bool:
    return bool(brand_pattern(brand).search(answer))


def _canonical_competitors(brand: dict) -> dict[str, str]:
    out = {}
    for c in brand.get("competitors", []):
        for alias in c.get("aliases", []) + [c["name"]]:
            out[alias] = c["name"]
    return out


def _list_items(answer: str) -> list[tuple[int | None, str]]:
    items = []
    for raw in answer.splitlines():
        m = LIST_LINE.match(raw.replace("**", ""))
        if m:
            items.append((int(m.group(1)) if m.group(1) else None, m.group(2).strip()))
    return items


def _title(item_text: str) -> str:
    return TITLE_SPLIT.split(item_text, 1)[0].strip()


def competitors_named(answer: str, brand: dict) -> list[str]:
    """Known competitors by alias, plus unknown names found as short Title Case list-item titles."""
    found, known = [], _canonical_competitors(brand)
    for alias in sorted(known, key=len, reverse=True):
        if re.search(rf"(?<![\w.]){re.escape(alias)}(?![\w])", answer) and known[alias] not in found:
            found.append(known[alias])
    pat = brand_pattern(brand)
    for _, text in _list_items(answer):
        title = re.sub(r"\(.*?\)", "", _title(text)).strip(" .")
        words = title.split()
        if not (1 <= len(words) <= 3) or pat.search(title) or title in known:
            continue
        if any(w.lower().strip(".,") in TITLE_STOPWORDS for w in words):
            continue
        if all(w[0].isupper() or w[0].isdigit() for w in words) and title not in found:
            if not any(known.get(a) == c for a in known for c in found if a == title):
                found.append(title)
    return found


def position(answer: str, brand: dict) -> tuple[str, int | None]:
    """Where the brand sits in the answer's ranking, not in its sources.

    1. Numbered list: the list number of the item whose title names the brand.
    2. Otherwise prose order: rank among all brands named (this brand + competitors), needs 2+.
    3. Otherwise mentioned-unranked. Returns (label, rank).
    """
    pat = brand_pattern(brand)
    if not pat.search(answer):
        return "not-shown", None
    numbered = [(n, t) for n, t in _list_items(answer) if n is not None]
    if numbered:
        for n, text in numbered:
            if pat.search(_title(text)):
                return POSITION_LABELS.get(n, "mentioned-unranked"), n
        return "mentioned-unranked", None
    entities = [(pat.search(answer).start(), brand["brand"])]
    for alias, name in _canonical_competitors(brand).items():
        m = re.search(rf"(?<![\w.]){re.escape(alias)}(?![\w])", answer)
        if m and name not in [e[1] for e in entities]:
            entities.append((m.start(), name))
    if len(entities) < 2:
        return "mentioned-unranked", None
    entities.sort()
    rank = [e[1] for e in entities].index(brand["brand"]) + 1
    return POSITION_LABELS.get(rank, "mentioned-unranked"), rank


def _brand_context(answer: str, brand: dict) -> list[str]:
    """Sentences that mention the brand, plus the sentence right after each."""
    pat, sents, keep = brand_pattern(brand), _sentences(answer), []
    for i, s in enumerate(sents):
        if pat.search(s):
            keep.extend(sents[i:i + 2])
    return list(dict.fromkeys(keep))


def sentiment(answer: str, brand: dict) -> str:
    pos = neg = 0
    for s in _brand_context(answer, brand):
        low = s.lower()
        pos += sum(1 for w in POSITIVE if re.search(rf"\b{re.escape(w)}\b", low))
        neg += sum(1 for w in NEGATIVE if re.search(rf"\b{re.escape(w)}\b", low))
    return "positive" if pos > neg else "negative" if neg > pos else "neutral"


def accuracy(answer: str, brand: dict) -> dict:
    """Check the answer against the fact sheet.

    right: facts stated correctly; wrong: facts contradicted (exact text quoted);
    omitted: facts not addressed; unverified: pricing claims (never judged right/wrong).
    """
    result = {"right": [], "wrong": [], "omitted": [], "unverified": []}
    if not brand_mentioned(answer, brand):
        return result
    context = _brand_context(answer, brand)
    blob = " ".join(context)
    for fact in brand["facts"]:
        wrong_hit = None
        for pattern in fact.get("wrong", []):
            for s in context:
                m = re.search(pattern, s)
                if m:
                    wrong_hit = {"id": fact["id"], "claim": fact["claim"], "quoted": m.group(0), "sentence": s}
                    break
            if wrong_hit:
                break
        if wrong_hit:
            result["wrong"].append(wrong_hit)
        elif any(re.search(p, blob) for p in fact.get("right", [])):
            result["right"].append({"id": fact["id"], "claim": fact["claim"]})
        else:
            result["omitted"].append({"id": fact["id"], "claim": fact["claim"]})
    for pattern in brand.get("pricing", {}).get("patterns", []):
        for s in context:
            m = re.search(pattern, s)
            if m:
                result["unverified"].append({"id": "pricing", "quoted": m.group(0), "sentence": s,
                                             "status": "unverified — check live"})
                break
    return result


def grade(answer_text: str, brand: dict, sources_cited: list[str] | None = None) -> dict:
    label, rank = position(answer_text, brand)
    urls = list(dict.fromkeys((sources_cited or []) + URL_RE.findall(answer_text)))
    return {
        "brand_mentioned": brand_mentioned(answer_text, brand),
        "position": label,
        "rank": rank,
        "sentiment": sentiment(answer_text, brand),
        "accuracy": accuracy(answer_text, brand),
        "competitors_named": competitors_named(answer_text, brand),
        "sources_cited": urls,
    }
