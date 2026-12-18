"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers
from collections.abc import Callable, Mapping


def _check_number(value, name="value"):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def _values_equal(left, right):
    """Equality check that never raises; incomparable values are unequal."""
    try:
        return bool(left == right)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument."""
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return unique elements of data in first-occurrence order.

    Works for both hashable and unhashable items.
    """
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_values_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every leaf equal to target with replacement.

    - list / tuple: each element is processed; the same container type is returned.
    - dict: values are processed (keys are kept); a dict is returned.
    - any other value: returned as replacement if equal to target, else unchanged.

    The input is not modified.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return replacement if _values_equal(data, target) else data


def _normalize_mapping(mapping):
    """Convert a Mapping or an iterable of (old, new) pairs into a list of pairs."""
    if isinstance(mapping, Mapping):
        return list(mapping.items())
    pairs = []
    try:
        iterator = iter(mapping)
    except TypeError:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")
    for pair in iterator:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("each mapping entry must be an (old, new) pair")
        pairs.append((pair[0], pair[1]))
    return pairs


def _lookup(value, pairs, hashable_table):
    """Return the mapped replacement for value, or value itself if unmapped."""
    try:
        if value in hashable_table:
            return hashable_table[value]
    except TypeError:
        # Unhashable value: fall through to linear comparison.
        pass
    else:
        return value if value not in hashable_table else hashable_table[value]
    for old, new in pairs:
        if _values_equal(value, old):
            return new
    return value


def batch_map_replace(data, mapping):
    """Replace many values at once according to mapping.

    mapping: a dict {old: new} or an iterable of (old, new) pairs.
    Replacement is single-pass: a replaced value is never replaced again.

    - list / tuple / dict inputs are processed recursively (dict keys are kept,
      dict values are processed) and the same kind is returned.
    - a single value is returned mapped, or unchanged if it has no mapping.
    """
    pairs = _normalize_mapping(mapping)
    hashable_table = {}
    for old, new in pairs:
        try:
            hashable_table.setdefault(old, new)
        except TypeError:
            continue

    def _process(item):
        if isinstance(item, list):
            return [_process(x) for x in item]
        if isinstance(item, tuple):
            return tuple(_process(x) for x in item)
        if isinstance(item, dict):
            return {key: _process(value) for key, value in item.items()}
        return _lookup(item, pairs, hashable_table)

    return _process(data)
