"""Data processing utilities for the local data processing platform.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""

from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for int or float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _matches(a: Any, b: Any) -> bool:
    """Equality check that does not treat bool and int/float as equal.

    Returns False instead of raising if the comparison itself fails.
    """
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if a is b:
        return True
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN, which has no ordering.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two int or float values")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not a list or tuple, or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError("create_adder requires an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in order of first appearance.

    Hashable items are deduplicated with a set; unhashable items (such as
    dicts or lists) are deduplicated by equality. ``True`` and ``1`` are
    considered distinct.

    Raises:
        TypeError: if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique requires a list or tuple")

    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            key = (isinstance(item, bool), item)
            hash(key)
        except TypeError:
            if not any(_matches(item, existing) for existing in result):
                result.append(item)
            continue
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` in ``data``.

    - If ``data`` equals ``target``, ``replacement`` is returned.
    - Dicts have their values processed (keys are kept unchanged).
    - Lists and tuples have their items processed and the same kind is returned.
    - Other values are returned unchanged when they do not match.

    The input is never mutated; a new structure is returned.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _lookup(value: Any, mapping: Dict[Any, Any]):
    """Return (True, new_value) if value maps to something, else (False, None)."""
    for old, new in mapping.items():
        if _matches(value, old):
            return True, new
    return False, None


def _map_value(data: Any, mapping: Dict[Any, Any]):
    if isinstance(data, dict):
        return {k: _map_value(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    found, new = _lookup(data, mapping)
    return new if found else data


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (old value -> new value).

    - Lists and tuples have each element mapped and the same kind is returned.
    - Dicts have their values mapped (keys are kept unchanged).
    - A single value is replaced if it appears in ``mapping``, otherwise returned unchanged.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires a dict mapping")
    return _map_value(data, mapping)
