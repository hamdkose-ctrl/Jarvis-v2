"""Deterministic completion evidence for bounded PC autonomy runs.

A report may say ``done`` only when it carries at least one step and every
step says ``done``. This is a completion gate, not a model judgement: it
cannot invent evidence, call a tool or change GoalState. The caller decides
what an ``incomplete`` report means for the queue.
"""
from __future__ import annotations

import copy

SCHEMA = "completion_verification.v1"
COMPLETE = "complete"
INCOMPLETE = "incomplete"
NOT_APPLICABLE = "not_applicable"


def verify(report):
    """Return a structured verdict without mutating the report."""
    if not isinstance(report, dict):
        return {"schema": SCHEMA, "state": INCOMPLETE, "reason": "Çalışma raporu geçersiz."}
    if report.get("status") != "done":
        return {"schema": SCHEMA, "state": NOT_APPLICABLE, "reason": "Rapor bitmiş değil."}
    steps = report.get("steps")
    if not isinstance(steps, list):
        return {"schema": SCHEMA, "state": INCOMPLETE, "reason": "Adım listesi geçersiz."}
    if not steps:
        return {"schema": SCHEMA, "state": INCOMPLETE, "reason": "Hiç adım yok; tamamlandı sayılmaz."}
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            return {"schema": SCHEMA, "state": INCOMPLETE,
                    "reason": str(index) + ". adım kaydı geçersiz."}
        if step.get("status") != "done":
            return {"schema": SCHEMA, "state": INCOMPLETE,
                    "reason": str(index) + ". adım bitmiş değil."}
    return {"schema": SCHEMA, "state": COMPLETE, "reason": ""}


def enforce(report):
    """Attach the verdict; downgrade a fake ``done`` to ``incomplete``."""
    if not isinstance(report, dict):
        raise ValueError("Çalışma raporu geçersiz.")
    result = copy.deepcopy(report)
    verdict = verify(result)
    result["completion"] = verdict
    if verdict["state"] == INCOMPLETE:
        result["status"] = "incomplete"
        result["text"] = verdict["reason"]
        result["blocker"] = verdict["reason"]
    return result
