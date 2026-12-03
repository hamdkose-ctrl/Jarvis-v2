"""Durable per-run budget ledger with one explicit grace reserve.

The ledger records steps and elapsed active seconds. It never grants
permission, approval or capability: exhaustion is a stop reason, not an
invitation to retry outside the profile. The fixed profiles are deliberately
small; callers opt into a larger profile instead of mutating limits at runtime.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import release_guard
from config import DATA_DIR

SCHEMA = "budget_ledger.v1"
DEFAULT_PROFILE = "medium"
PROFILES = {
    "small": {"steps": 4, "seconds": 360, "grace": 1},
    "medium": {"steps": 8, "seconds": 1800, "grace": 1},
    "large": {"steps": 16, "seconds": 14400, "grace": 1},
}
DEFAULT_ROOT = DATA_DIR / "autonomy" / "budget"


def _profile(name):
    if not isinstance(name, str) or name not in PROFILES:
        raise ValueError("Bütçe profili geçersiz.")
    return dict(PROFILES[name])


def path_for(root, owner):
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("Bütçe sahibi geçersiz.")
    digest = hashlib.sha256(owner.encode("utf-8")).hexdigest()[:24]
    return Path(root) / (digest + ".json")


class BudgetLedger:
    def __init__(self, owner, profile, root, started_at, *, spent_steps=0,
                 spent_seconds=0.0, grace_used=0, updated_at=None):
        self.owner = owner
        self.profile = profile
        self.config = _profile(profile)
        self.root = Path(root)
        self.started_at = float(started_at)
        self.spent_steps = int(spent_steps)
        self.spent_seconds = float(spent_seconds)
        self.grace_used = int(grace_used)
        self.updated_at = self.started_at if updated_at is None else float(updated_at)
        self.path = path_for(self.root, owner)
        self._check()

    def _check(self):
        if (self.spent_steps < 0 or self.grace_used < 0
                or self.grace_used > self.config["grace"]
                or self.spent_seconds < 0
                or self.spent_steps > self.config["steps"] + self.config["grace"]
                or not math.isfinite(self.started_at) or not math.isfinite(self.spent_seconds)
                or self.spent_seconds > self.config["seconds"] + 1e-9):
            raise ValueError("Bütçe defteri değerleri geçersiz.")

    def _elapsed(self, now):
        moment = time.time() if now is None else float(now)
        return max(0.0, moment - self.started_at)

    def remaining_steps(self):
        return max(0, self.config["steps"] - self.spent_steps)

    def remaining_seconds(self, *, now=None):
        return max(0.0, self.config["seconds"] - max(min(self.config["seconds"], self._elapsed(now)), self.spent_seconds))

    def grace_remaining(self):
        return max(0, self.config["grace"] - self.grace_used)

    def exhausted(self):
        return self.remaining_steps() == 0

    def can_step(self, *, seconds=0.0, now=None, use_grace=False):
        if seconds < 0:
            raise ValueError("Bütçe adım süresi geçersiz.")
        if self.remaining_steps() == 0 and not (use_grace and self.grace_remaining()):
            return False
        return self._elapsed(now) + float(seconds) <= self.config["seconds"]

    def record(self, *, seconds=0.0, now=None, use_grace=False):
        """Record an already-attempted step; elapsed time never rejects it."""
        if seconds < 0:
            raise ValueError("Bütçe adım süresi geçersiz.")
        moment = time.time() if now is None else float(now)
        if self.remaining_steps() == 0:
            if not (use_grace and self.grace_remaining()):
                raise ValueError("Bütçe adımı olmadan yeni adım kaydedilemez.")
            self.grace_used += 1
        self.spent_steps += 1
        self.spent_seconds = max(self.spent_seconds, min(self.config["seconds"], self._elapsed(moment) + max(0.0, float(seconds))))
        self.updated_at = moment
        self._check()
        self.save()

    def spend(self, *, seconds=0.0, now=None, use_grace=False):
        """Adım öncesi kapı; süre/limit doluysa False döner ve hiçbir şey yazmaz."""
        if not self.can_step(seconds=seconds, now=now, use_grace=use_grace):
            return False
        self.record(seconds=seconds, now=now, use_grace=use_grace)
        return True
    def snapshot(self, *, now=None):
        return {"schema": SCHEMA, "profile": self.profile,
                "steps": self.config["steps"], "seconds": self.config["seconds"],
                "spent_steps": self.spent_steps, "spent_seconds": round(self.spent_seconds, 3),
                "remaining_steps": self.remaining_steps(),
                "remaining_seconds": round(self.remaining_seconds(now=now), 3),
                "grace": self.config["grace"], "grace_used": self.grace_used,
                "grace_remaining": self.grace_remaining(),
                "started_at": self.started_at, "updated_at": self.updated_at}

    def payload(self):
        return {"schema": SCHEMA, "owner": self.owner, "profile": self.profile,
                "started_at": self.started_at, "spent_steps": self.spent_steps,
                "spent_seconds": self.spent_seconds, "grace_used": self.grace_used,
                "updated_at": self.updated_at}

    def save(self):
        self.root.mkdir(parents=True, exist_ok=True)
        release_guard.atomic(self.path, json.dumps(self.payload(), ensure_ascii=False,
                                                  sort_keys=True).encode("utf-8"))


def start(owner, profile=DEFAULT_PROFILE, *, root=None, now=None):
    moment = time.time() if now is None else float(now)
    ledger = BudgetLedger(owner, profile, root or DEFAULT_ROOT, moment)
    ledger.save()
    return ledger


def load(root, owner):
    path = path_for(root, owner)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(payload, dict) or payload.get("schema") != SCHEMA
            or payload.get("owner") != owner):
        raise ValueError("Bütçe defteri şeması geçersiz.")
    return BudgetLedger(owner, payload.get("profile"), root, payload.get("started_at"),
                        spent_steps=payload.get("spent_steps", 0),
                        spent_seconds=payload.get("spent_seconds", 0),
                        grace_used=payload.get("grace_used", 0),
                        updated_at=payload.get("updated_at"))
