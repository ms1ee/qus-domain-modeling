"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

import numbers


def _is_real_number(value):
    """Return True for real numeric values (bool is excluded)."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _as_list(data, func_name):
    """Convert a list or tuple to a list; reject other types."""
    if isinstance(data, (list, tuple)):
        return list(data)
    raise TypeError(f"{func_name} expects a list or tuple, got {type(data).__name__}")


def _safe_equal(value, target):
    """Equality check that never raises (e.g. for array-like objects)."""
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    The original order is preserved. ``data`` must be a list or tuple and
    ``condition`` must be callable.
    """
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    items = _as_list(data, "filter_data")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``."""
    if not _is_real_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` in order of first appearance.

    Works for hashable and unhashable elements alike.
    """
    items = _as_list(data, "extract_unique")
    result = []
    seen = set()
    for item in items:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(_safe_equal(existing, item) for existing in result):
                continue
        result.append(item)
    return result


def _transform(value, lookup):
    """Recursively transform ``value``.

    ``lookup(value)`` returns a tuple ``(matched, new_value)``. When a value
    matches, its replacement is returned without descending further.
    Lists, tuples and dict values are processed recursively, preserving
    the container type.
    """
    matched, new_value = lookup(value)
    if matched:
        return new_value
    if isinstance(value, dict):
        return {key: _transform(item, lookup) for key, item in value.items()}
    if isinstance(value, list):
        return [_transform(item, lookup) for item in value]
    if isinstance(value, tuple):
        return tuple(_transform(item, lookup) for item in value)
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed), a tuple,
    or a single value. The same kind of object is returned.
    """

    def lookup(value):
        if _safe_equal(value, target):
            return True, replacement
        return False, None

    return _transform(data, lookup)


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict ``{old: new}``. A key that is a list, set or
    frozenset is treated as a group: every member of the group is mapped to
    the value. Tuples are treated as single keys. ``data`` may be a list, a
    dict (only its values are processed), a tuple, or a single value.
    The same kind of object is returned.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects mapping to be a dict")

    pairs = []
    for key, new_value in mapping.items():
        if isinstance(key, (list, set, frozenset)):
            group = list(key)
        else:
            group = [key]
        for old_value in group:
            pairs.append((old_value, new_value))

    def lookup(value):
        for old_value, new_value in pairs:
            if _safe_equal(value, old_value):
                return True, new_value
        return False, None

    return _transform(data, lookup)
