"""Data processing utilities.

Public API:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from collections import Counter
from numbers import Real


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _require_sequence(data, func_name):
    """Ensure data is a list or tuple and return it as a list."""
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"{func_name} requires a list or tuple, got {type(data).__name__}")
    return list(data)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return the items of data for which condition(item) is truthy.

    Items that satisfy the condition are retained; items that do not are dropped.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _require_sequence(data, "filter_data")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("create_adder requires a real numeric argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return elements that occur exactly once in data, preserving original order."""
    items = _require_sequence(data, "extract_unique")
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [item for item in items if items.count(item) == 1]


def _values_equal(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, tuple, dict (only values are processed), or a single value.
    The returned object has the same kind as the input.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _values_equal(data, target):
        return replacement
    return data


def _normalize_mapping(mapping):
    """Accept a dict or an iterable of (old, new) pairs and return a dict."""
    if isinstance(mapping, dict):
        return dict(mapping)
    if isinstance(mapping, (list, tuple)):
        result = {}
        for pair in mapping:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise TypeError("mapping pairs must be (old, new) two-element sequences")
            result[pair[0]] = pair[1]
        return result
    raise TypeError("mapping must be a dict or a list of (old, new) pairs")


def _map_leaf(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return _map_leaf(data, mapping)


def batch_map_replace(data, mapping):
    """Apply a batch of replacements in a single pass.

    mapping is a dict {old: new} or a list of (old, new) pairs.
    Replacements are not chained: a replaced value is never replaced again.
    data may be a list, tuple, dict (only values are processed), or a single value.
    The returned object has the same kind as the input.
    """
    normalized = _normalize_mapping(mapping)
    return _batch_map(data, normalized)
