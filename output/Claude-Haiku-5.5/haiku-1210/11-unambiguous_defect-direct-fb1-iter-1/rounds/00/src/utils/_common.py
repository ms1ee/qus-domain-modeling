"""Shared helpers used by the utils modules."""

from typing import Any, Tuple


def is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def strict_equal(a: Any, b: Any) -> bool:
    """Equality that does not treat bool and non-bool values as equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def lookup_mapping(value: Any, mapping: dict) -> Tuple[bool, Any]:
    """Look up value in mapping.

    Returns (True, new_value) when found, otherwise (False, None).
    Hashable values use a dict lookup; unhashable values fall back to a scan.
    """
    try:
        hash(value)
    except TypeError:
        for key, new_value in mapping.items():
            if strict_equal(key, value):
                return True, new_value
        return False, None
    if value in mapping:
        return True, mapping[value]
    return False, None
