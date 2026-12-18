"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

from collections.abc import Mapping
from typing import Any, Callable, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True if value is an int or float (bool excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric inputs and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two numeric (int or float) arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a list of items from data for which condition(item) is truthy.

    Raises TypeError if data is not iterable (or is a string/bytes/None)
    or if condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not numeric.
    """
    if not _is_number(n):
        raise TypeError("n must be a numeric value (int or float)")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of data, preserving first-occurrence order.

    Works with unhashable elements (e.g. dicts, lists) by falling back to
    equality comparison.
    """
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc

    result: List[Any] = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against collected items
            if not any(item == existing for existing in result):
                result.append(item)
    return result


def _replace_single(value, target, replacement):
    """Replace value if it equals target, otherwise return it unchanged."""
    try:
        matched = value == target
    except Exception:  # pragma: no cover - defensive for odd __eq__ implementations
        matched = False
    if isinstance(matched, bool) and matched:
        return replacement
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list: returns a new list with each element processed recursively.
    - tuple: returns a new tuple with each element processed recursively.
    - dict: returns a new dict; values are processed recursively, keys are kept.
    - any other value: returned as replacement if equal to target, else unchanged.

    The replacement itself is not traversed further.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return _replace_single(data, target, replacement)


def _map_value(value, mapping: Mapping):
    """Map a single value through mapping, returning value unchanged if absent."""
    try:
        if value in mapping:
            return mapping[value]
        return value
    except TypeError:
        # Unhashable value: fall back to equality search
        for old, new in mapping.items():
            try:
                if value == old:
                    return new
            except Exception:
                continue
        return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    mapping must be a dict (or Mapping) of {old_value: new_value}.
    - list: returns a new list with each element mapped.
    - tuple: returns a new tuple with each element mapped.
    - dict: returns a new dict whose values are mapped (keys are kept).
    - any other value: returns mapping[value] if present, else value.

    Replacements are not chained (a mapped value is not mapped again).
    Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    return _map_value(data, mapping)
