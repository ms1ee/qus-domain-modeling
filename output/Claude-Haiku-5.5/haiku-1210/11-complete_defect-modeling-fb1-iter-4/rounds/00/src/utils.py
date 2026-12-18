"""Data processing utilities for the localized data processing platform.

Functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _same(a, b):
    """Strict equality: same type and equal value.

    Prevents values such as True and 1 from being treated as the same element
    during replacement or mapping.
    """
    return type(a) is type(b) and a == b


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises:
        TypeError: if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError("create_adder requires an int or float")

    def adder(x):
        return x + n

    adder.__name__ = "adder_{}".format(n)
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each unique element of ``data``,
    preserving the original order.

    Hashable elements are deduplicated with a set; unhashable elements (such as
    lists or dicts) are deduplicated by equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    result = []
    seen = set()
    unhashable_seen = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if item in unhashable_seen:
                continue
            unhashable_seen.append(item)
        result.append(item)
    return result


def _replace(value, target, replacement):
    if _same(value, target):
        return replacement
    if isinstance(value, list):
        return [_replace(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace(v, target, replacement) for v in value)
    if isinstance(value, dict):
        return {k: _replace(v, target, replacement) for k, v in value.items()}
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed; keys are kept),
    a tuple, or a single value. The returned object has the same kind as ``data``.
    Matching uses strict equality (same type and equal value).
    The replacement itself is not searched further.
    """
    return _replace(data, target, replacement)


def _mapping_pairs(mapping):
    """Normalize a mapping into a list of (old, new) pairs.

    Accepts a dict, or a list/tuple of 2-element (old, new) pairs.
    """
    if isinstance(mapping, dict):
        return list(mapping.items())
    if isinstance(mapping, (list, tuple)):
        pairs = []
        for pair in mapping:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("mapping pairs must be (old, new) 2-element sequences")
            pairs.append((pair[0], pair[1]))
        return pairs
    raise TypeError("mapping must be a dict or a list of (old, new) pairs")


def _map_value(value, pairs):
    for old, new in pairs:
        if _same(value, old):
            return new
    return value


def _batch(value, pairs):
    if isinstance(value, list):
        return [_batch(v, pairs) for v in value]
    if isinstance(value, tuple):
        return tuple(_batch(v, pairs) for v in value)
    if isinstance(value, dict):
        return {k: _batch(v, pairs) for k, v in value.items()}
    return _map_value(value, pairs)


def batch_map_replace(data, mapping):
    """Apply a batch of replacements in one pass.

    ``mapping`` is a dict {old: new} or a list of (old, new) pairs. Every element
    of ``data`` equal (same type and value) to some ``old`` is replaced with the
    corresponding ``new``. If several pairs match, the first one wins. Replaced
    values are not mapped again (no chaining).

    ``data`` may be a list, a dict (only values are processed), a tuple, or a
    single value. The returned object has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is neither a dict nor a list/tuple of pairs.
        ValueError: if a pair in a list mapping is not a 2-element sequence.
    """
    pairs = _mapping_pairs(mapping)
    return _batch(data, pairs)
