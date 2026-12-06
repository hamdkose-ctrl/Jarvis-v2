"""Core reminder proposal field validation. The primary model selects title, time and recurrence."""
from __future__ import annotations

import re

_REPEAT_OK = re.compile(r'^(?:weekdays|daily|weekly:[0-6]|monthly:(?:[1-9]|[12]\d|3[01])|unknown)$')
_WHEN_OK = re.compile(r'^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?$')


def valid_args(title: object, when: object, repeat: object) -> bool:
    """Shape check Core applies to Brain-proposed values (types, bounds, formats)."""
    if title is not None and (not isinstance(title, str) or len(title) > 200):
        return False
    if when is not None and (not isinstance(when, str) or _WHEN_OK.fullmatch(when) is None):
        return False
    if repeat is not None and (not isinstance(repeat, str) or _REPEAT_OK.fullmatch(repeat) is None):
        return False
    return True
