"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving de-duplication, and recursive / batch replacement helpers.
Standard library only.
"""

import math


def _is_real_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_nan(value):
    return isinstance(value, float) and math.isnan(value)


def _same(value, target):
    """Equality that does not treat bool and non-bool values as equal (e.g. True vs 1)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _transform(value, leaf):
    """Apply ``leaf`` to every non-container value, recursing into list, tuple and dict.

    Dict keys are left untouched; only values are processed. The container
    kind of the input is preserved in the output.
    """
    if isinstance(value, dict):
        return {key: _transform(item, leaf) for key, item in value.items()}
    if isinstance(value, list):
        return [_transform(item, leaf) for item in value]
    if isinstance(value, tuple):
        return tuple(_transform(item, leaf) for item in value)
    return leaf(value)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input (bool is rejected) and
    ValueError for NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two int/float values (bool is not allowed)")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not an iterable
    collection (strings and bytes are rejected).
    """
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    if isinstance(data, (str, bytes, bytearray)):
        raise TypeError("filter_data expects a list-like collection, not a string")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("filter_data expects an iterable data argument") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    ``n`` must be an int or float (bool is rejected).
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a numeric (int/float) argument")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.addend = n
    return adder


def extract_unique(data):
    """Return a new list with duplicates removed, keeping the first occurrence order.

    Works for hashable and unhashable items. Equality follows Python ``==``
    semantics (e.g. 1 and 1.0 are considered duplicates).
    """
    result = []
    seen = set()
    unhashable = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if item in unhashable:
                continue
            unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every element equal to ``target`` inside nested structures.

    - ``data`` may be a list, a tuple, a dict (values are processed, keys are kept)
      or a single value.
    - Nested containers are traversed recursively.
    - Returns the same kind of structure as the input; the input is not mutated.
    - Bool values are never matched against non-bool targets (True is not 1).
    """
    return _transform(data, lambda v: replacement if _same(v, target) else v)


def batch_map_replace(data, mapping):
    """Replace elements using a mapping of ``old -> new`` pairs in one pass.

    - ``mapping`` must be a dict; every element of ``data`` that is a key of
      ``mapping`` is replaced with the corresponding value.
    - ``data`` may be a list, a tuple, a dict (values are processed, keys are kept)
      or a single value; the same kind of structure is returned.
    - Unhashable elements are left unchanged.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires mapping to be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            return value
        return value

    return _transform(data, leaf)
