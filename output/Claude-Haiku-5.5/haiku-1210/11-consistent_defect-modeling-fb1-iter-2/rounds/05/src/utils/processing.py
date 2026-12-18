"""Core data processing functions.

Modules implemented here:
    - Numeric Comparator        : compare_numbers
    - Conditional Filter        : filter_data
    - Dynamic Adder Generator   : create_adder
    - Unique List Extractor     : extract_unique
    - Recursive Replacer        : recursive_replace
    - Batch Mapper & Replacer   : batch_map_replace
"""

import math
import numbers
from collections import Counter


def _ensure_number(value, name):
    """Raise if value is not a numeric type supporting ordering, or is NaN."""
    if not isinstance(value, numbers.Number):
        raise TypeError(
            f"{name} must be a number, got {type(value).__name__}"
        )
    if isinstance(value, complex):
        raise TypeError(f"{name} must be an orderable number, got complex")
    try:
        is_nan = math.isnan(value)
    except (TypeError, ValueError):
        is_nan = False
    if is_nan:
        raise ValueError(f"{name} must not be NaN")


def _to_list(data, name="data"):
    """Materialise any iterable into a new list, raising TypeError otherwise."""
    try:
        return list(data)
    except TypeError:
        raise TypeError(
            f"{name} must be iterable, got {type(data).__name__}"
        ) from None


def _is_match(value, target):
    """Equality test that never propagates comparison exceptions."""
    if value is target:
        return True
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a number.
        ValueError: if either argument is NaN.
    """
    _ensure_number(a, "a")
    _ensure_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Items that meet the criteria are retained in their original order. The
    original input is not modified.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _to_list(data)
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument.

    Returns:
        callable(x) -> x + n

    Raises:
        TypeError: if n is not a number.
        ValueError: if n is NaN.
    """
    _ensure_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in data, keeping original order.

    Equality is determined by ``==``; unhashable elements are supported.
    """
    items = _to_list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements present: fall back to equality-based counting.
        return [item for item in items if items.count(item) == 1]


def _replace_value(value, target, replacement):
    # An element equal to the target is replaced as a whole, even if it is a container.
    if _is_match(value, target):
        return replacement
    if isinstance(value, list):
        return [_replace_value(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace_value(v, target, replacement) for v in value)
    if isinstance(value, dict):
        return {k: _replace_value(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    Elements equal to target are replaced as a whole (including containers).
    Otherwise lists, tuples and dict values are traversed recursively (dict
    keys are not changed). The input is not modified; a new structure of the
    same kind is returned.
    """
    return _replace_value(data, target, replacement)


_GROUP_KEY_TYPES = (tuple, set, frozenset)


def _build_flat_mapping(mapping):
    """Flatten a mapping whose keys may be element groups.

    Group keys (tuple, set or frozenset) map every member to the associated
    value. Direct (single element) keys take precedence over group members.
    """
    if not isinstance(mapping, dict):
        raise TypeError(
            f"mapping must be a dict, got {type(mapping).__name__}"
        )
    flat = {}
    for key, value in mapping.items():
        if isinstance(key, _GROUP_KEY_TYPES):
            for member in key:
                flat[member] = value
    for key, value in mapping.items():
        if not isinstance(key, _GROUP_KEY_TYPES):
            flat[key] = value
    return flat


def _map_value(value, flat):
    if isinstance(value, list):
        return [_map_value(v, flat) for v in value]
    if isinstance(value, tuple):
        return tuple(_map_value(v, flat) for v in value)
    if isinstance(value, dict):
        return {k: _map_value(v, flat) for k, v in value.items()}
    try:
        if value in flat:
            return flat[value]
    except TypeError:
        # Unhashable leaf value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Apply a batch mapping {old: new} to data in a single pass.

    Keys of mapping may also be groups (tuple, set or frozenset) of elements
    that all map to the same new value. Replacements are not chained: a value
    produced by the mapping is never mapped again.

    data may be a list, a tuple, a dict (values are processed; keys are not)
    or a single value. The same kind of structure is returned.

    Raises:
        TypeError: if mapping is not a dict.
    """
    flat = _build_flat_mapping(mapping)
    return _map_value(data, flat)
