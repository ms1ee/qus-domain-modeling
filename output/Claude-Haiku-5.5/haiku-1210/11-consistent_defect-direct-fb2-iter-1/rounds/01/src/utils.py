"""Data processing utilities.

Public API:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
import numbers
from collections import Counter


def _is_real(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    for value in (a, b):
        if not _is_real(value):
            raise TypeError(f"compare_numbers expects real numbers, got {type(value).__name__}")
        if isinstance(value, float) and math.isnan(value):
            raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    Items are kept when the condition is satisfied; items failing the condition are dropped.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be iterable") from None
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real(n):
        raise TypeError(f"create_adder expects a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, preserving original order.

    Two elements are considered the same only if they have the same type and equal values,
    so ``1``, ``1.0`` and ``True`` are distinct elements. Works for hashable and unhashable
    elements alike.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError:
        raise TypeError("data must be iterable") from None

    keys = []
    for item in items:
        try:
            hash(item)
            keys.append((type(item), item))
        except TypeError:
            keys.append((type(item), None))  # placeholder; compared by equality below

    hashable_flags = []
    for item in items:
        try:
            hash(item)
            hashable_flags.append(True)
        except TypeError:
            hashable_flags.append(False)

    if all(hashable_flags):
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]

    # Unhashable elements present: count occurrences by type and equality.
    def same(a, b):
        return type(a) is type(b) and a == b

    return [
        item for index, item in enumerate(items)
        if sum(1 for other in items if same(other, item)) == 1
    ]


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` within ``data``.

    - list: returns a new list with each element processed recursively.
    - dict: returns a new dict whose values are processed recursively (keys are kept).
    - any other value: returns ``replacement`` if it equals ``target``, otherwise the value itself.

    The replacement itself is not searched further.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return replacement if data == target else data


def _build_pairs(mapping):
    """Convert a mapping into a list of (old, new) pairs.

    Two forms are accepted for each entry:
      - direct form:  {old: new}                 (a single source value)
      - group form:   {new: [old1, old2, ...]}   (a group of source values, list/tuple/set/frozenset)
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    pairs = []
    for key, value in mapping.items():
        if isinstance(value, (list, tuple, set, frozenset)):
            for old in value:
                pairs.append((old, key))
        else:
            pairs.append((key, value))
    return pairs


def _make_lookup(pairs):
    """Build a lookup structure: a dict for hashable sources and a list for unhashable ones."""
    table = {}
    fallback = []
    for old, new in pairs:
        try:
            hash(old)
        except TypeError:
            fallback.append((old, new))
            continue
        if old not in table:
            table[old] = new
    return table, fallback


def _apply_lookup(value, table, fallback):
    """Return the mapped replacement for value, or value itself when unmapped."""
    try:
        if value in table:
            return table[value]
    except TypeError:
        # value is unhashable; it can only match unhashable sources.
        pass
    for old, new in fallback:
        if value == old:
            return new
    return value


def batch_map_replace(data, mapping):
    """Apply a batch of replacements to ``data`` in a single pass.

    ``mapping`` is a dict and may mix two forms (see ``_build_pairs``):
      - {old: new} replaces ``old`` with ``new``;
      - {new: [old1, old2, ...]} replaces every element of the group with ``new``.

    Replacements are not chained: a replaced value is never replaced again.

    - list: returns a new list, processed recursively.
    - dict: returns a new dict whose values are processed (keys are kept).
    - any other value: returns the mapped value, or the value itself if unmapped.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    table, fallback = _make_lookup(_build_pairs(mapping))

    def process(value):
        if isinstance(value, list):
            return [process(item) for item in value]
        if isinstance(value, dict):
            return {key: process(item) for key, item in value.items()}
        return _apply_lookup(value, table, fallback)

    return process(data)
