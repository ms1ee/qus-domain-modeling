"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""
from collections import Counter
from collections.abc import Mapping
from numbers import Real


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    Note: NaN operands compare as equal (returns 0), following
    the ordinary comparison semantics of the operands.
    """
    if not isinstance(a, Real) or not isinstance(b, Real):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not
    iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Return a function ``f(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not isinstance(n, Real):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``.

    The original order is preserved. Elements are compared by type and
    value, so values of different types (e.g. ``1``, ``1.0`` and ``True``)
    are not treated as occurrences of the same element. Unhashable
    elements are supported as well, at O(n^2) cost.
    Raises TypeError if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    try:
        keys = [(type(item), item) for item in items]
        counts = Counter(keys)
        return [item for item, key in zip(items, keys) if counts[key] == 1]
    except TypeError:
        # Fallback for unhashable elements.
        return [
            item
            for item in items
            if sum(
                1
                for other in items
                if type(other) is type(item) and other == item
            ) == 1
        ]


def _is_equal(value, target):
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` in ``data``.

    - If ``data`` equals ``target`` it is replaced by ``replacement``.
    - Lists and tuples are processed element by element and returned as
      the same kind.
    - Dicts are returned as new dicts; keys are kept unchanged and values
      are processed recursively.
    - Any other value is returned unchanged.
    """
    if _is_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def _lookup(value, mapping):
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return False, value


def _map_value(value, mapping):
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    found, new_value = _lookup(value, mapping)
    return new_value if found else value


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` (old -> new).

    - Each element found in ``mapping`` is replaced by its mapped value.
    - Replacement is single-pass: mapped values are not mapped again, so
      ``{1: 2, 2: 3}`` maps ``1`` to ``2`` (not ``3``).
    - Lists, tuples and dicts (values only; keys are kept) are processed
      recursively and returned as the same kind.

    Raises TypeError if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a Mapping (e.g. dict)")
    return _map_value(data, mapping)
