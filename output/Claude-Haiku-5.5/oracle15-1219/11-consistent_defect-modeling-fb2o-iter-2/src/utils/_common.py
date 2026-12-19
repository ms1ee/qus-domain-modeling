"""Shared validation helpers used by the utility modules."""

import math
from collections.abc import Iterable, Mapping
from numbers import Real
from typing import Any, List


def check_real_number(value: Any, name: str) -> None:
    """Raise TypeError/ValueError unless ``value`` is a usable real number."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def ensure_iterable(data: Any, name: str = "data") -> List[Any]:
    """Return ``data`` as a list, rejecting strings, bytes, mappings and non-iterables."""
    if data is None or isinstance(data, (str, bytes, bytearray, Mapping)):
        raise TypeError(f"{name} must be a list-like iterable, got {type(data).__name__}")
    if not isinstance(data, Iterable):
        raise TypeError(f"{name} must be iterable, got {type(data).__name__}")
    return list(data)


def values_equal(a: Any, b: Any) -> bool:
    """Equality that keeps booleans distinct from integers (True != 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False
