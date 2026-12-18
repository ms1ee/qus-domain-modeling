"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

import math
import numbers
from typing import Any, Callable, Dict, Iterable, List, Mapping


def _ensure_real_number(value: Any, name: str) -> None:
    """Raise TypeError/ValueError if value is not a usable real number."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    _ensure_real_number(a, "a")
    _ensure_real_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: a list (or tuple / other iterable, except str/bytes/dict).
        condition: a callable taking one item and returning a truthy value.

    Raises:
        TypeError: if condition is not callable or data is not an iterable collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError("data must be a list or another non-mapping iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Args:
        n: a real number (bool is rejected).

    Returns:
        A callable add(x) returning x + n.

    Raises:
        TypeError: if n is not a real number.
        ValueError: if n is NaN.
    """
    _ensure_real_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of data, keeping the order of first occurrence.

    Works for hashable and unhashable items (unhashable items are compared by ==).

    Raises:
        TypeError: if data is not an iterable collection.
    """
    if isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError("data must be a list or another non-mapping iterable")

    result: list = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list: returns a new list with each element processed recursively.
    - dict: returns a new dict with keys preserved and values processed recursively.
    - any other value: returns replacement if value == target, else the value itself.

    The return type matches the input type.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if _values_equal(data, target):
        return replacement
    return data


def _values_equal(a, b) -> bool:
    """Equality check that never raises and keeps bool/int distinct."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _build_mapping(mapping) -> Dict[Any, Any]:
    """Normalize mapping input into a dict.

    Accepts a dict/Mapping or an iterable of (old, new) pairs.
    """
    if isinstance(mapping, Mapping):
        return dict(mapping)
    if isinstance(mapping, (str, bytes)) or not isinstance(mapping, Iterable):
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")
    result: Dict[Any, Any] = {}
    for pair in mapping:
        try:
            old, new = pair
        except (TypeError, ValueError):
            raise TypeError("each mapping entry must be an (old, new) pair") from None
        result[old] = new
    return result


def _map_single(value, mapping: Dict[Any, Any]):
    """Map a single value using mapping; unhashable values are returned unchanged."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        return value
    return value


def batch_map_replace(data, mapping):
    """Replace values in data according to mapping (old -> new), in one simultaneous pass.

    - list: returns a new list with each element mapped.
    - dict: returns a new dict with keys preserved and values mapped.
    - single value: returns the mapped value (or the value itself if not in mapping).

    Replacements are not chained: a value mapped to another mapped key is not
    mapped again.

    Args:
        data: a list, a dict, or a single value.
        mapping: a dict {old: new} or an iterable of (old, new) pairs.

    Raises:
        TypeError: if mapping is not a valid mapping specification.
    """
    table = _build_mapping(mapping)
    if isinstance(data, list):
        return [_map_single(item, table) for item in data]
    if isinstance(data, dict):
        return {key: _map_single(value, table) for key, value in data.items()}
    return _map_single(data, table)
