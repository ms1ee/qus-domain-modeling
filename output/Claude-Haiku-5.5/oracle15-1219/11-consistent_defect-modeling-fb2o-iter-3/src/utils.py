"""Core data processing utilities.

Provides numeric comparison, conditional filtering, adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

import math
from numbers import Real
from typing import Any, Callable


def _ensure_real(value: Any, name: str) -> None:
    """Raise TypeError if value is not a real (non-bool) number."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    To drop items that match a rule instead, pass a negated condition, e.g.
    ``filter_data(items, lambda x: not is_noise(x))``.

    Raises:
        TypeError: if condition is not callable or data is None.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the distinct elements of data, keeping the first occurrence of each
    and preserving original order (deduplication).

    Example: [1, 2, 2, 3, 1] -> [1, 2, 3]
    """
    items = list(data)
    try:
        seen = set()
        result = []
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result
    except TypeError:
        # Unhashable elements: fall back to equality-based comparison.
        result = []
        for item in items:
            if not any(item == kept for kept in result):
                result.append(item)
        return result


def _values_equal(value, target) -> bool:
    """Equality check that never raises and tolerates array-like comparisons."""
    if value is target:
        return True
    try:
        return bool(value == target)
    except (TypeError, ValueError):
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list, tuple: elements are processed and the same container type is returned.
    - dict: values are processed (keys are left unchanged) and a dict is returned.
    - any other value: returned as-is or replaced if it equals target.

    An element equal to target is replaced as a whole (containers included);
    replacement values are not traversed further.
    """

    def _walk(value):
        if _values_equal(value, target):
            return replacement
        if isinstance(value, dict):
            return {key: _walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [_walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_walk(item) for item in value)
        return value

    return _walk(data)


def batch_map_replace(data, mapping):
    """Replace many elements at once according to mapping (old -> new).

    mapping may be a dict or an iterable of (old, new) pairs.
    - list, tuple: elements are mapped (nested containers are processed too).
    - dict: values are mapped (keys are left unchanged) and a dict is returned.
    - any other value: mapped if it is a key of mapping, otherwise returned as-is.

    Raises:
        TypeError: if mapping cannot be converted to a dictionary.
    """
    try:
        table = dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc

    def _lookup(value):
        try:
            if value in table:
                return True, table[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return False, value

    def _walk(value):
        found, new_value = _lookup(value)
        if found:
            return new_value
        if isinstance(value, dict):
            return {key: _walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [_walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_walk(item) for item in value)
        return value

    return _walk(data)
