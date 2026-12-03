"""Deterministic wake simulation harness for OTO pre-investments.

This module never admits work into GoalState and never calls a model. It
exercises the existing Runtime Event owner with synthetic events so pause
retention, bounded retention and resume coalescing can be measured before the
autonomous wake loop exists.
"""
from __future__ import annotations

from modules import runtime_event

SCHEMA = "wake_simulation.v1"
MAX_RETAINED = 16


def _key(row):
    return (row["source_event_key"], row["source_generation"], row["subject_version"])


def _order(row):
    return (float(row["occurred_at"]), row["event_id"])


def _rows(values):
    if not isinstance(values, (list, tuple)):
        raise ValueError("Uyanma olay listesi geçersiz.")
    return [runtime_event.validate(value) for value in values]


def _retain(rows, limit):
    if type(limit) is not int or limit < 1:
        raise ValueError("Uyanma biriktirme sınırı geçersiz.")
    unique = {}
    for row in rows:
        unique.setdefault(row["event_id"], row)
    ordered = sorted(unique.values(), key=_order)
    dropped = max(0, len(ordered) - limit)
    return ordered[dropped:], dropped


def simulate(events, subscription, *, seen=None, paused=False, retained=(), limit=MAX_RETAINED):
    """Process one bounded batch; paused batches retain instead of accepting."""
    if not isinstance(seen, (set, frozenset)) and seen is not None:
        raise ValueError("Uyanma dedup kaydı geçersiz.")
    if not isinstance(paused, bool):
        raise ValueError("Uyanma pause durumu geçersiz.")
    rows = _rows(events)
    held = _rows(retained)
    observed = set(seen or ())
    if paused:
        kept, dropped = _retain(held + rows, limit)
        kept = [row for row in kept if row["event_id"] not in observed]
        return {"schema": SCHEMA, "state": "paused", "accepted": [], "retained": kept,
                "seen": sorted(observed),
                "counts": {"accepted": 0, "duplicate": 0, "stale": 0,
                           "coalesced": 0, "retained": len(kept), "dropped": dropped}}
    accepted = []
    counts = {"accepted": 0, "duplicate": 0, "stale": 0, "coalesced": 0,
              "retained": 0, "dropped": 0}
    groups = {}
    eligible = [row for row in held if row["event_id"] not in observed]
    for row in eligible:
        key = _key(row)
        old = groups.get(key)
        if old is None or _order(row) > _order(old):
            groups[key] = row
    counts["coalesced"] = len(eligible) - len(groups)
    pending = sorted(groups.values(), key=_order) + rows
    for row in pending:
        try:
            accepted.append(runtime_event.accept(row, subscription, observed))
        except runtime_event.DuplicateEventError:
            counts["duplicate"] += 1
        except runtime_event.StaleEventError:
            counts["stale"] += 1
    counts["accepted"] = len(accepted)
    return {"schema": SCHEMA, "state": "running", "accepted": accepted, "retained": [],
            "seen": sorted(observed), "counts": counts}


def render(report):
    """One honest operator line; no event payload or identity is printed."""
    counts = report["counts"]
    if report["state"] == "paused":
        return ("Uyanma simülasyonu: " + str(counts["retained"]) + " olay birikti, "
                + str(counts["dropped"]) + " sınır dışı atıldı; kabul yok.")
    return ("Uyanma simülasyonu: " + str(counts["accepted"]) + " kabul, "
            + str(counts["duplicate"]) + " yinelenen, " + str(counts["stale"]) + " bayat, "
            + str(counts["coalesced"]) + " birleşti.")
