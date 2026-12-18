"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from collections.abc import Mapping
from numbers import Number


def _is_number(value):
    """Return True for real numeric values (booleans are excluded)."""
    return isinstance(value, Number) and not isinstance(value, bool)


def _same(a, b):
    """Strict equality: equal values of different bool-ness are not the same."""
    try:
        return a == b and isinstance(a, bool) == isinstance(b, bool)
    except Exception:  # pragma: no cover - defensive for exotic __eq__
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two numeric values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a list of items from ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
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

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("adder parameter n must be a numeric value")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` in first-occurrence order.

    Works for hashable and unhashable elements alike.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    unhashable = []
    for item in iterator:
        try:
            hash(item)
        except TypeError:
            if any(item == existing for existing in result):
                continue
            unhashable.append(item)
            result.append(item)
            continue

        if item in seen or any(item == u for u in unhashable):
            continue
        seen.add(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list / tuple: a new list / tuple is returned with each element processed.
    - dict: a new dict is returned; keys are kept and values are processed.
    - any other value: returned as ``replacement`` when it equals ``target``,
      otherwise returned unchanged.

    The replacement itself is not further processed.
    """
    if _same(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _lookup(value, mapping):
    """Return (found, mapped_value) for a scalar value."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values cannot be mapping keys.
        pass
    return False, value


def batch_map_replace(data, mapping):
    """Apply a batch mapping ``{old: new, ...}`` to ``data`` in a single pass.

    - list / tuple: each element is mapped (nested containers are processed too).
    - dict: a new dict is returned; keys are kept and values are processed.
    - single value: returned as its mapped value when present in ``mapping``,
      otherwise returned unchanged.

    Mapped values are not re-mapped, so chained replacements do not occur.
    Raises TypeError if ``mapping`` is not a mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {k: _batch_map(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    _, value = _lookup(data, mapping)
    return value if _lookup(data, mapping)[0] else data
