"""Data processing utilities.

Public interface:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value):
    return isinstance(value, float) and value != value


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function that adds ``n`` to its argument.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__doc__ = f"Add {n!r} to x."
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order.

    Works with hashable and unhashable elements. Raises TypeError if ``data``
    is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _same(a, b):
    """Equality that does not treat booleans as equal to integers."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    try:
        return bool(a == b)
    except Exception:
        return False


def _transform(data, lookup):
    """Walk ``data`` recursively, replacing matched values.

    ``lookup(value)`` returns ``(matched, new_value)``. Lists, tuples and dict
    values are traversed; dict keys are kept unchanged. A value that matches
    is replaced and not traversed further. Containers keep their kind.
    """
    matched, new_value = lookup(data)
    if matched:
        return new_value
    if isinstance(data, list):
        return [_transform(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, lookup) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, lookup) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, a dict (whose values are processed), a tuple, or a
    single value. The return value has the same kind as the input.
    """
    def lookup(value):
        if _same(value, target):
            return True, replacement
        return False, value

    return _transform(data, lookup)


def batch_map_replace(data, mapping):
    """Replace many values in one pass using ``mapping`` (old -> new).

    ``data`` may be a list, a dict (whose values are processed), a tuple, or a
    single value. Replacements are not chained: a replaced value is not
    looked up again. The return value has the same kind as the input.
    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def lookup(value):
        for old, new in mapping.items():
            if _same(value, old):
                return True, new
        return False, value

    return _transform(data, lookup)
