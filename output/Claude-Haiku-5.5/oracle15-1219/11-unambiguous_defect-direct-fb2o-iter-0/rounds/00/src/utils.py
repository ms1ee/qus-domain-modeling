"""Data processing utilities.

Provides a numeric comparator, a conditional filter, a dynamic adder factory,
an order-preserving unique extractor, a recursive replacer and a batch
mapper/replacer.
"""

import math
import numbers

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _check_real(value, name):
    """Ensure ``value`` is a real, non-NaN number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{name} must not be NaN")


def _safe_equal(a, b):
    """Equality check that never raises; falls back to identity on error."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if ``a < b``, 0 if ``a == b`` and 1 if ``a > b``.

    Raises:
        TypeError: if either argument is not a real number (bools included).
        ValueError: if either argument is NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises:
        TypeError: if ``condition`` is not callable, ``data`` is not
            iterable, or ``data`` is a string/bytes object.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a list-like iterable, not str/bytes")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError(
            f"data must be iterable, got {type(data).__name__}"
        ) from None
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
        ValueError: if ``n`` is NaN.
    """
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of the unique elements of ``data`` in first-occurrence
    order.

    Hashable items are deduplicated through a set; unhashable items (such as
    lists or dicts) are deduplicated by equality comparison.

    Note: values that compare equal and hash equal (e.g. ``1``, ``1.0`` and
    ``True``) are considered duplicates of each other.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError(
            f"data must be iterable, got {type(data).__name__}"
        ) from None

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
        try:
            hash(item)
            hashable = True
        except TypeError:
            hashable = False

        if hashable:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        else:
            if any(_safe_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _replace_value(value, target, replacement):
    """Replace ``value`` if it equals ``target``; otherwise recurse into
    containers."""
    if _safe_equal(value, target):
        return replacement
    if isinstance(value, (dict, list, tuple)):
        return _replace_structure(value, target, replacement)
    return value


def _replace_structure(data, target, replacement):
    if isinstance(data, dict):
        return {
            key: _replace_value(val, target, replacement)
            for key, val in data.items()
        }
    if isinstance(data, list):
        return [_replace_value(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(_replace_value(v, target, replacement) for v in data)
    return _replace_value(data, target, replacement)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with
    ``replacement``.

    - ``data`` as a list: returns a new list of the same kind.
    - ``data`` as a tuple: returns a new tuple.
    - ``data`` as a dict: returns a new dict; only the values are processed,
      keys are kept unchanged.
    - ``data`` as a single value: returns ``replacement`` if it equals
      ``target``, otherwise the value itself.

    Nested lists, tuples and dicts are processed recursively. The original
    input is never modified.
    """
    return _replace_structure(data, target, replacement)


def _map_value(value, mapping):
    """Map ``value`` through ``mapping`` (single pass) or recurse into
    containers."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: it cannot be a mapping key.
        pass
    if isinstance(value, (dict, list, tuple)):
        return _map_structure(value, mapping)
    return value


def _map_structure(data, mapping):
    if isinstance(data, dict):
        return {key: _map_value(val, mapping) for key, val in data.items()}
    if isinstance(data, list):
        return [_map_value(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(_map_value(v, mapping) for v in data)
    return _map_value(data, mapping)


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (a dict of
    ``old -> new``).

    Every element of ``data`` that is a key of ``mapping`` is replaced by the
    corresponding value. The replacement is performed in a single pass, so
    chained mappings (a->b, b->c) are not applied transitively.

    - ``data`` as a list, tuple or dict (values only) returns the same kind.
    - ``data`` as a single value returns the mapped value or the value itself.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(
            f"mapping must be a dict, got {type(mapping).__name__}"
        )
    return _map_structure(data, mapping)
