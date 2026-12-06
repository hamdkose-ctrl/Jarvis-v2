"""Cross-device read-only continuity over the verified Core work cards.

Device/session metadata does not identify an owner or grant authority.
There is no independent active-task pointer or legacy executor view.
"""
from __future__ import annotations

import re
from typing import Any

_ID = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


def _metadata_id(value: str | None, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if not _ID.fullmatch(text):
        raise ValueError(f"{field} geçersiz.")
    return text


def snapshot(owner: str, *, device_id: str = "", session_id: str = "") -> dict[str, Any]:
    """Observe at most 25 current Core cards; no model, worker or new approval."""
    from modules import team_center, service_store
    service_store.identity(owner)
    device = _metadata_id(device_id, "device_id")
    session = _metadata_id(session_id, "session_id")
    rows, warnings = team_center.jobs_snapshot(owner, canonical_only=True)
    return {
        "owner": owner,
        "device_id": device,
        "session_id": session,
        "goals": [{"id": row["id"], "state": row["state"],
                   "verification_status": row["verification_status"]}
                  for row in rows],
        "warnings": warnings,
        "authority": "core",
        "permission_granted": False,
    }
