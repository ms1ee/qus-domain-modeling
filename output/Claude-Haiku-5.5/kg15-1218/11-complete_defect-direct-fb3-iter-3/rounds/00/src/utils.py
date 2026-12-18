"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
Standard library only (Python 3.10+).
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects int or float arguments, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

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
    """Create a function that adds the fixed number ``n`` to its argument.

    Returns:
        A callable ``adder(x)`` returning ``x + n``.

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError(f"n must be int or float, got {type(n).__name__}")

    def adder(x):
        if not _is_number(x):
            raise TypeError(f"adder expects int or float, got {type(x).__name__}")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements of ``data`` in first-occurrence order.

    Hashable and unhashable items are both supported. Equality follows
    Python's ``==`` semantics (so ``1`` and ``1.0`` are considered equal).

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to linear equality check.
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _replace_item(item, target, replacement):
    """Replace ``item`` if it equals ``target``; otherwise recurse into containers."""
    if item == target:
        return replacement
    return _recursive_process(item, target, replacement)


def _recursive_process(data, target, replacement):
    """Process a container recursively, or return a single value unchanged."""
    if isinstance(data, list):
        return [_replace_item(x, target, replacement) for x in data]
    if isinstance(data, tuple):
        return tuple(_replace_item(x, target, replacement) for x in data)
    if isinstance(data, dict):
        return {k: _replace_item(v, target, replacement) for k, v in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be:
      * a list (elements are processed recursively, a new list is returned),
      * a dict (values are processed recursively, keys are kept; a new dict is returned),
      * a tuple (processed like a list, a new tuple is returned),
      * a single value (returns ``replacement`` if it equals ``target``, else the value).

    Nested containers are processed at any depth. The input is not mutated.
    """
    if isinstance(data, (list, tuple, dict)):
        return _recursive_process(data, target, replacement)
    if data == target:
        return replacement
    return data


def _map_item(item, mapping):
    """Map a single item through ``mapping`` if it is a key; otherwise recurse."""
    try:
        if item in mapping:
            return mapping[item]
    except TypeError:
        # Unhashable item cannot be a mapping key; fall through to recursion.
        pass
    return _batch_process(item, mapping)


def _batch_process(data, mapping):
    """Process containers recursively, or map a single value."""
    if isinstance(data, list):
        return [_map_item(x, mapping) for x in data]
    if isinstance(data, tuple):
        return tuple(_map_item(x, mapping) for x in data)
    if isinstance(data, dict):
        return {k: _map_item(v, mapping) for k, v in data.items()}
    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        pass
    return data


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (old value -> new value).

    ``data`` may be:
      * a list (each element is mapped; nested containers are processed),
      * a dict (values are mapped and processed; keys are kept),
      * a tuple (processed like a list),
      * a single value (returns the mapped value, or the value itself if unmapped).

    Each value is looked up once (single pass), so mapped results are not mapped again.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_process(data, mapping)
