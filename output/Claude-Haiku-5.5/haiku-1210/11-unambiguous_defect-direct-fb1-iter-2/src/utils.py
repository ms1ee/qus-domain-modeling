"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)

Notes:
    * Numbers are ``int`` or ``float`` values; ``bool`` is rejected.
    * Element matching in ``recursive_replace`` and ``batch_map_replace`` is
      strict about type, so ``True`` never matches ``1`` and ``1`` never
      matches ``1.0``.
"""

from collections.abc import Iterable, Mapping


def _is_number(value):
    """Return True for int/float values (bool excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(value, target):
    """Strict equality: same type and equal value."""
    return type(value) is type(target) and value == target


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects int or float arguments")
    if (isinstance(a, float) and a != a) or (isinstance(b, float) and b != b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not an int or float.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the unique elements of ``data`` preserving first-occurrence order.

    Hashable items are deduplicated via a set; unhashable items (such as
    lists or dicts) are deduplicated by equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("data must be iterable")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace ``target`` with ``replacement`` in nested data.

    * list, tuple: returns the same container type with elements processed.
    * dict: returns a new dict; keys are kept, values are processed.
    * any other value: returned as ``replacement`` if it strictly matches
      ``target``, otherwise returned unchanged.

    The returned value has the same kind as ``data``.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _same(data, target):
        return replacement
    return data


def _map_value(value, mapping):
    """Return the mapped value for a scalar, or the value itself if unmapped."""
    try:
        found = value in mapping
    except TypeError:
        # Unhashable value cannot be a key of the mapping.
        return value
    if not found:
        return value
    for key, new_value in mapping.items():
        if _same(value, key):
            return new_value
    return value


def batch_map_replace(data, mapping):
    """Apply a batch mapping ``{old: new}`` to every element of ``data``.

    The mapping is applied in one pass (simultaneously), so replacements are
    not re-mapped. Nested lists, tuples and dict values are processed
    recursively; dict keys are kept unchanged. The returned value has the
    same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a dict-like object.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    return _batch(data, mapping)


def _batch(data, mapping):
    if isinstance(data, list):
        return [_batch(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch(value, mapping) for key, value in data.items()}
    return _map_value(data, mapping)
