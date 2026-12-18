"""Data processing utilities (Data Processing Module).

Functions:
    compare_numbers(a, b)                       -> -1 / 0 / 1
    filter_data(data, condition)                -> list
    create_adder(n)                             -> callable(x)
    extract_unique(data)                        -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
from collections import Counter
from numbers import Real
from typing import Any, Callable, Dict, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _as_iterable(data: Any, name: str = "data") -> Iterable:
    """Ensure data is an iterable collection (strings and bytes are rejected)."""
    if data is None or isinstance(data, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a non-string iterable collection")
    try:
        return iter(data)
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable collection") from exc


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 1 if a > b, 0 if they are equal.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_real_number(value):
            raise TypeError(f"compare_numbers expects real numbers, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition: Callable[[Any], Any]) -> List[Any]:
    """Return a new list containing the items for which ``condition(item)`` is truthy.

    The original input is not modified. To drop the items that match a
    criterion (e.g. when cleaning logs), pass a negated condition, such as
    ``lambda item: not is_noise(item)``.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not a collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in _as_iterable(data) if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError(f"create_adder expects a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> List[Any]:
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Works with unhashable elements (such as dicts or lists) by falling back to
    equality-based counting.
    """
    items = list(_as_iterable(data))
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements present: count using equality.
        result = []
        for item in items:
            occurrences = sum(1 for other in items if other == item)
            if occurrences == 1:
                result.append(item)
        return result


def _values_equal(a: Any, b: Any) -> bool:
    """Equality that avoids treating booleans as equal to integers."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` inside ``data``.

    - If ``data`` equals ``target``, ``replacement`` is returned.
    - Lists and tuples are processed element by element (same type returned).
    - Dicts have their values processed; keys are left unchanged.
    - Any other value is returned unchanged if it does not match ``target``.

    The input is not modified; a new structure is returned.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _build_mapping(mapping) -> Dict[Any, Any]:
    """Normalize a mapping: a dict, or an iterable of (old, new) pairs."""
    if isinstance(mapping, dict):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc


def _map_value(value: Any, mapping: Dict[Any, Any]) -> Any:
    """Apply the mapping to a single value, recursing into containers."""
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar-like value: cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (old value -> new value).

    - A list (or tuple) has each element mapped; nested containers are processed.
    - A dict has its values mapped; keys are left unchanged.
    - A single value is returned mapped (or unchanged if not in ``mapping``).

    Replacements are applied in a single pass, so a new value is never
    replaced again. The input is not modified.
    """
    normalized = _build_mapping(mapping)
    return _map_value(data, normalized)
