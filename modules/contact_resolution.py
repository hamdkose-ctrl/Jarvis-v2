"""General, data-driven contact mention resolution.

The resolver compares a spoken mention with the actual names supplied by the
owner (contact book, visible WhatsApp chats). It does not carry a list of
per-name spellings, suffixes or sentence patterns: the model owns the meaning,
this module only ranks observed names and fails closed when the answer is not
unique.
"""
from __future__ import annotations

import unicodedata
from difflib import SequenceMatcher
from typing import Any, Iterable, Mapping

EXACT = 1.0
PREFIX = 0.93
UNIQUE_THRESHOLD = 0.88
AMBIGUOUS_THRESHOLD = 0.76
MARGIN = 0.04

_TR_FOLD = str.maketrans("ıİşŞçÇğĞüÜöÖ", "iissccgguuoo")


def normalize(value: Any) -> str:
    """Language-neutral comparison key: case, Turkish letters, marks and spacing."""
    text = str(value or "").casefold().translate(_TR_FOLD)
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if ch.isalnum())


def _candidate_name(item: Any) -> str:
    if isinstance(item, Mapping):
        value = item.get("name") or item.get("display_name") or ""
    else:
        value = item
    return " ".join(str(value or "").split())[:120]


def _score(mention: str, candidate: str) -> float:
    if not mention or not candidate:
        return 0.0
    if mention == candidate:
        return EXACT
    # A grounded mention can carry an inflection while the observed contact
    # name does not. A long prefix is evidence, not permission to choose.
    # Four-letter given names (Ayşe) must still reach their longer contact
    # names, while three-letter names (Ali) only match exactly: a prefix of a
    # different person is not evidence enough to select them.
    forward = len(mention) >= 4 and len(candidate) >= 5 and candidate.startswith(mention)
    backward = len(candidate) >= 4 and mention.startswith(candidate)
    if (min(len(mention), len(candidate)) >= 5 or forward or backward) and (
            mention.startswith(candidate) or candidate.startswith(mention)):
        return PREFIX
    return SequenceMatcher(None, mention, candidate).ratio()


def resolve(mention: Any, candidates: Iterable[Any]) -> dict[str, Any]:
    """Resolve one mention against observed names without inventing a contact.

    Returns exactly one of ``unique``, ``ambiguous`` or ``missing``. The
    caller still owns recipient selection and send approval.
    """
    needle = normalize(mention)
    if not needle:
        return {"status": "missing", "match": None, "candidates": []}
    rows: dict[str, float] = {}
    original: dict[str, str] = {}
    for item in candidates or ():
        name = _candidate_name(item)
        key = normalize(name)
        if not key or key in original:
            continue
        original[key] = name
        rows[key] = _score(needle, key)
    if not rows:
        return {"status": "missing", "match": None, "candidates": []}
    ranked = sorted(rows.items(), key=lambda pair: pair[1], reverse=True)
    top_key, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    exact = [key for key, score in ranked if score == EXACT]
    if len(exact) == 1:
        return {"status": "unique", "match": original[exact[0]],
                "score": EXACT, "candidates": []}
    if len(exact) > 1:
        return {"status": "ambiguous", "match": None,
                "candidates": [original[key] for key in exact[:5]]}
    # Only an exact compact key or a long prefix (a spoken inflection) can
    # become unique. A fuzzy ratio is never permission to choose a recipient:
    # one fuzzy candidate is missing, two close candidates are ambiguous.
    if top_score == PREFIX and top_score - second_score >= MARGIN:
        return {"status": "unique", "match": original[top_key],
                "score": round(top_score, 4), "candidates": []}
    near = [key for key, score in ranked if score >= AMBIGUOUS_THRESHOLD]
    if len(near) >= 2:
        return {"status": "ambiguous", "match": None,
                "candidates": [original[key] for key in near[:5]]}
    return {"status": "missing", "match": None, "candidates": []}
