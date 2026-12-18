"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import numbers


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value):
    """Return True if value is a NaN number (NaN is the only value not equal to itself)."""
    try:
        return value != value
    except Exception:
        return False


def _equals(a, b):
    """Equality check that keeps booleans distinct from integers and never raises."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _check_iterable(data, name):
    """Ensure data is a non-None iterable."""
    if data is None:
        raise TypeError(f"{name} must be an iterable, not None")
    try:
        iter(data)
    except TypeError:
        raise TypeError(f"{name} must be an iterable, got {type(data).__name__}") from None


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric arguments (booleans are rejected)
    and ValueError for NaN values.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects real numeric arguments")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    _check_iterable(data, "data")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number (booleans are rejected).
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__qualname__ = adder.__name__
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, preserving first-occurrence order.

    Works for hashable and unhashable elements (unhashable ones are compared by equality).
    Raises TypeError if data is not iterable.
    """
    _check_iterable(data, "data")
    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_equals(item, existing) for existing in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - If data itself equals target, replacement is returned.
    - Lists and tuples are processed element by element and returned as the same kind.
    - Dicts are returned as dicts whose values are processed (keys are kept unchanged).
    - Any other value is returned unchanged.
    The replacement value is not searched further.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _build_pairs(mapping):
    """Convert a mapping into an ordered list of (old_element, new_value) pairs.

    A tuple key is treated as an element group: every element of the tuple
    is mapped to the value of that key.
    """
    pairs = []
    for key, value in mapping.items():
        if isinstance(key, tuple):
            for element in key:
                pairs.append((element, value))
        else:
            pairs.append((key, value))
    return pairs


def _apply_pairs(data, pairs):
    """Apply the (old, new) pairs to data, recursing into lists, tuples and dict values."""
    for old, new in pairs:
        if _equals(data, old):
            return new
    if isinstance(data, list):
        return [_apply_pairs(item, pairs) for item in data]
    if isinstance(data, tuple):
        return tuple(_apply_pairs(item, pairs) for item in data)
    if isinstance(data, dict):
        return {key: _apply_pairs(value, pairs) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace many elements at once according to mapping.

    mapping is a dict {old: new}. A tuple key (a, b, c) is an element group:
    each of a, b, c is replaced by the associated value. When several entries
    match, the first one in mapping order wins.

    data may be a list, a dict (values are processed) or a single value; the
    same kind is returned. Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    pairs = _build_pairs(mapping)
    return _apply_pairs(data, pairs)
