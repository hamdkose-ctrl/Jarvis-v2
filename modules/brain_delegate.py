"""Expose registered specialists to the existing durable goal planner."""
from __future__ import annotations

from modules import team_center


def catalog(owner):
    """Expose choices to the existing durable planner, without an extra model call."""
    # OFFICE_V40_DESCRIPTION: expose the same stored role to the existing planner.
    return [{'id':m['id'],'name':m['name'],'tools':m['tools'],'tags':m['tags'], **({'description':m['description']} if m.get('description') else {})}
            for m in team_center.members(owner) if m.get('enabled',True)]


def assign(owner,tool,request,preferred=None):
    return team_center.assign(owner,tool,request,preferred)
