"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
Only the Python standard library is used.
"""

from __future__ import annotations

from numbers import Real
from typing import Any, Callable, Dict, Iterable, List, Tuple


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_nan(value: Any) -> bool:
    """Return True when value is a NaN float-like number."""
    try:
        return value != value  # NaN is the only value not equal to itself
    except Exception:
        return False


def _is_hashable(value: Any) -> bool:
    """Return True when value can be used as a dict key / set member."""
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _safe_equals(left: Any, right: Any) -> bool:
    """Equality check that never raises; comparison errors count as unequal."""
    try:
        return bool(left == right)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans rejected).
        ValueError: if either argument is NaN, which has no ordering.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError(
            f"compare_numbers expects real numbers, got {type(a).__name__} and {type(b).__name__}"
        )
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of data for which condition(item) is truthy.

    Raises:
        TypeError: if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("filter_data requires an iterable data collection")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder expects a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of data, keeping first-occurrence order.

    Works with unhashable elements (e.g. lists or dicts) through equality checks.

    Raises:
        TypeError: if data is not iterable.
    """
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError("extract_unique requires an iterable data collection")
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    result: List[Any] = []
    for item in data:
        if _is_hashable(item):
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        else:
            if any(_safe_equals(item, previous) for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _map_leaves(data: Any, fn: Callable[[Any], Any]) -> Any:
    """Apply fn to every non-container leaf while preserving container kinds.

    Dict values are processed (keys are kept), lists and tuples are rebuilt
    with the same type.
    """
    if isinstance(data, dict):
        return {key: _map_leaves(value, fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_map_leaves(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_leaves(item, fn) for item in data)
    return fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (its values are processed), a tuple, or a single
    value. The returned object is of the same kind as the input; the original
    input is not modified.
    """

    def replace(item: Any) -> Any:
        return replacement if _safe_equals(item, target) else item

    return _map_leaves(data, replace)


def _normalize_mapping(mapping) -> List[Tuple[Any, Any]]:
    """Convert a dict or an iterable of (old, new) pairs into a list of pairs."""
    if isinstance(mapping, dict):
        return list(mapping.items())
    if isinstance(mapping, (str, bytes)) or not isinstance(mapping, Iterable):
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")
    pairs: List[Tuple[Any, Any]] = []
    for pair in mapping:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise TypeError("each mapping entry must be an (old, new) pair")
        pairs.append((pair[0], pair[1]))
    return pairs


def batch_map_replace(data, mapping):
    """Replace many elements at once according to mapping.

    mapping is a dict {old: new} or an iterable of (old, new) pairs. When several
    entries match the same element, the first one wins. Elements without a match
    are kept unchanged. data may be a list, a dict (values are processed), a
    tuple, or a single value; the returned object is of the same kind.

    Raises:
        TypeError: if mapping has an invalid form.
    """
    pairs = _normalize_mapping(mapping)

    hashable_lookup: Dict[Any, Any] = {}
    unhashable_pairs: List[Tuple[Any, Any]] = []
    for old, new in pairs:
        if _is_hashable(old):
            hashable_lookup.setdefault(old, new)
        else:
            unhashable_pairs.append((old, new))

    def replace(item: Any) -> Any:
        if _is_hashable(item) and item in hashable_lookup:
            return hashable_lookup[item]
        for old, new in unhashable_pairs:
            if _safe_equals(item, old):
                return new
        return item

    return _map_leaves(data, replace)
