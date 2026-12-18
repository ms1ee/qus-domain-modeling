"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

import numbers


def _is_real_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _equals(a, b):
    """Type-aware equality: avoids treating True as equal to 1 (and vice versa)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _ensure_iterable_data(data):
    """Validate that data is a list-like sequence (list or tuple)."""
    if not isinstance(data, (list, tuple)):
        raise TypeError("data must be a list or tuple, got %s" % type(data).__name__)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
    """
    if not _is_real_number(a):
        raise TypeError("a must be a real number, got %s" % type(a).__name__)
    if not _is_real_number(b):
        raise TypeError("b must be a real number, got %s" % type(b).__name__)
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if data is not a list/tuple or condition is not callable.
    """
    _ensure_iterable_data(data)
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its single argument.

    Raises:
        TypeError: if n is not a real number (bool is rejected).
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number, got %s" % type(n).__name__)

    def adder(x):
        return x + n

    adder.__name__ = "add_%s" % (n,)
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order.

    Works with unhashable elements as well (falls back to equality comparison).

    Raises:
        TypeError: if data is not a list/tuple.
    """
    _ensure_iterable_data(data)
    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against kept items.
            if any(_equals(item, existing) for existing in result):
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list  -> returns a new list with processed elements
    - tuple -> returns a new tuple with processed elements
    - dict  -> returns a new dict whose values are processed (keys are kept)
    - other -> returns replacement if equal to target, otherwise the value itself

    The replacement is not searched further (no recursive re-substitution).
    """

    def _process(value):
        if isinstance(value, list):
            return [_process(v) for v in value]
        if isinstance(value, tuple):
            return tuple(_process(v) for v in value)
        if isinstance(value, dict):
            return {k: _process(v) for k, v in value.items()}
        if _equals(value, target):
            return replacement
        return value

    return _process(data)


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping {old_value: new_value}.

    - list / tuple: each element is mapped (nested structures are processed)
    - dict: values are processed (keys are kept)
    - single value: returned mapped if present in mapping, otherwise unchanged

    Replacement is single-pass: mapped values are not mapped again.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict, got %s" % type(mapping).__name__)

    def _lookup(value):
        # Try a fast hash lookup first, then verify with type-aware equality.
        try:
            if value in mapping:
                for key, new_value in mapping.items():
                    if _equals(key, value):
                        return True, new_value
        except TypeError:
            pass
        for key, new_value in mapping.items():
            if _equals(key, value):
                return True, new_value
        return False, None

    def _process(value):
        if isinstance(value, list):
            return [_process(v) for v in value]
        if isinstance(value, tuple):
            return tuple(_process(v) for v in value)
        if isinstance(value, dict):
            return {k: _process(v) for k, v in value.items()}
        found, new_value = _lookup(value)
        return new_value if found else value

    return _process(data)
