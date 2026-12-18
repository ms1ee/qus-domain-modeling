"""Data processing utilities.

Provides the core data processing functions used by the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement, and batch mapping/replacement.
"""

from numbers import Real
from typing import Any, Callable, Dict, Iterable, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_real_number(value: Any) -> bool:
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN is the only value not equal to itself
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing items of ``data`` for which ``condition`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Works for hashable and unhashable elements alike.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result: List[Any] = []
    seen = set()
    for item in items:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def _matches(value: Any, target: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    Nested lists, tuples and dict values are traversed. Dict keys are not
    replaced. The returned structure has the same kind as the input.
    A matched value is replaced by ``replacement`` as-is (not traversed).
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def batch_map_replace(data, mapping: Dict[Any, Any]):
    """Replace elements according to ``mapping`` (old -> new) throughout ``data``.

    All replacements are applied in a single pass, so a replaced value is
    never mapped again. Lists, tuples and dict values are traversed; dict
    keys are left untouched. The returned structure has the same kind as the input.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _lookup(value: Any, mapping: Dict[Any, Any]):
    """Return (found, new_value) for a single value."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return False, value


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    found, new_value = _lookup(data, mapping)
    return new_value if found else data
