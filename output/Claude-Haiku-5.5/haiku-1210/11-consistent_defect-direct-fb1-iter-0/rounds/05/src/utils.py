"""Data processing utilities.

Provides the core data processing functions of the platform:

- compare_numbers: universal numeric comparison returning -1 / 0 / 1
- filter_data: keep the items that satisfy a condition function
- create_adder: build an addition function with a fixed addend
- extract_unique: keep elements that occur exactly once, preserving order
- recursive_replace: replace a target value throughout nested structures
- batch_map_replace: apply a whole old->new mapping throughout nested structures
"""

import math
import numbers
from collections import Counter


def _is_real_number(value):
    """Return True for real numbers.

    bool is a subclass of int in Python and is therefore treated as a
    numeric value (True == 1, False == 0).
    """
    return isinstance(value, numbers.Real)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN (no ordering exists).
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy.

    Args:
        data: an iterable of data items.
        condition: a callable taking one item and returning a truthy value
            for items that must be retained.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a real numeric argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``.

    The original order of the surviving elements is preserved. Unhashable
    elements are supported through a slower equality-based fallback.
    """
    items = list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements (e.g. lists or dicts): fall back to equality.
        return [
            item
            for item in items
            if sum(1 for other in items if other == item) == 1
        ]


def _map_structure(data, leaf_fn):
    """Apply ``leaf_fn`` to every leaf of a nested structure.

    Only lists and dicts are containers: lists are traversed element by
    element and dict values are processed (keys are kept). Every other
    object, including tuples, is treated as a single value.
    """
    if isinstance(data, list):
        return [_map_structure(item, leaf_fn) for item in data]
    if isinstance(data, dict):
        return {key: _map_structure(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    Args:
        data: a list, a dict (its values are processed, keys are kept) or a
            single value. Nested combinations are supported.
        target: the value to be replaced (compared with ``==``).
        replacement: the value that replaces ``target``.

    Returns:
        The same kind of structure as ``data`` with replacements applied, or
        the replaced single value.
    """
    def leaf(value):
        try:
            matched = bool(value == target)
        except Exception:
            matched = False
        return replacement if matched else value

    return _map_structure(data, leaf)


def _normalize_mapping(mapping):
    """Return ``mapping`` as a dict.

    Accepts a dict directly, or an iterable of (old, new) pairs.

    Raises:
        TypeError: if the mapping cannot be interpreted as old -> new pairs.
    """
    if isinstance(mapping, dict):
        return mapping
    if isinstance(mapping, (str, bytes)):
        raise TypeError("mapping must be a dict or a sequence of pairs")
    try:
        pairs = list(mapping)
        result = {}
        for pair in pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise TypeError("each mapping entry must be an (old, new) pair")
            old, new = pair
            result[old] = new
        return result
    except TypeError as exc:
        raise TypeError("mapping must be a dict or a sequence of pairs") from exc


def batch_map_replace(data, mapping):
    """Replace many values at once using ``mapping`` (old value -> new value).

    Each leaf is looked up in ``mapping`` exactly once, so replacement values
    are never mapped again (no chained replacement). Unhashable leaves are
    left unchanged.

    Args:
        data: a list, a dict (its values are processed, keys are kept) or a
            single value. Nested combinations are supported.
        mapping: a dict whose keys are the values to replace and whose values
            are their replacements, or an iterable of (old, new) pairs.

    Returns:
        The same kind of structure as ``data`` with mapped replacements, or
        the mapped single value.

    Raises:
        TypeError: if ``mapping`` is neither a dict nor a sequence of pairs.
    """
    table = _normalize_mapping(mapping)

    def leaf(value):
        try:
            if value in table:
                return table[value]
        except TypeError:
            # Unhashable leaf cannot be a mapping key.
            pass
        return value

    return _map_structure(data, leaf)
