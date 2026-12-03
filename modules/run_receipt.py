"""Sealed, tamper-evident receipt for one bounded autonomy run.

The receipt is metadata, not execution authority. It binds the persisted
report body, finish time and step count into one SHA-256 digest so a later
reader can detect edits without trusting the writer. No secret, credential or
provider payload is added here.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time

SCHEMA = "run_receipt.v1"


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _steps(report):
    steps = report.get("steps")
    if not isinstance(steps, list):
        raise ValueError("Çalışma raporu adım listesi geçersiz.")
    return steps


def _material(report, receipt):
    body = copy.deepcopy(report)
    body.pop("receipt", None)
    # The local file path is environment metadata, not part of the run.
    body.pop("report", None)
    return {"report": body,
            "receipt": {key: receipt.get(key) for key in ("schema", "at", "status", "steps")}}


def build(report, *, at=None):
    """Return a copy of the report carrying a sealed receipt."""
    if not isinstance(report, dict):
        raise ValueError("Çalışma raporu geçersiz.")
    body = copy.deepcopy(report)
    body.pop("receipt", None)
    receipt = {"schema": SCHEMA, "at": time.time() if at is None else at,
               "status": str(body.get("status") or ""),
               "steps": len(_steps(body))}
    receipt["digest"] = _digest(_material(body, receipt))
    body["receipt"] = receipt
    return body


def verify(report):
    """Raise ValueError unless the receipt matches the report exactly."""
    if not isinstance(report, dict):
        raise ValueError("Çalışma raporu geçersiz.")
    receipt = report.get("receipt")
    if (not isinstance(receipt, dict)
            or set(receipt) != {"schema", "at", "status", "steps", "digest"}
            or receipt.get("schema") != SCHEMA):
        raise ValueError("Çalışma makbuzu şeması geçersiz.")
    if not isinstance(receipt.get("at"), (int, float)) or isinstance(receipt["at"], bool):
        raise ValueError("Çalışma makbuzu zamanı geçersiz.")
    if type(receipt.get("steps")) is not int or receipt["steps"] < 0:
        raise ValueError("Çalışma makbuzu adım sayısı geçersiz.")
    if len(_steps(report)) != receipt["steps"]:
        raise ValueError("Çalışma makbuzu adım sayısı raporla eşleşmiyor.")
    if not isinstance(receipt.get("digest"), str) or len(receipt["digest"]) != 64:
        raise ValueError("Çalışma makbuzu özeti geçersiz.")
    if _digest(_material(report, receipt)) != receipt["digest"]:
        raise ValueError("Çalışma makbuzu raporla eşleşmiyor.")
    return True
