"""Data processing utilities.

Provides the Data Processing Module functions:
- compare_numbers: universal numeric comparison
- filter_data: custom-condition filtering
- create_adder: dynamic adder generator
- extract_unique: order-preserving unique extraction
- recursive_replace: recursive replacement in nested structures
- batch_map_replace: batch mapping and replacement
"""

import math


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _safe_equal(a, b):
    """Equality check that never raises and keeps bool and int distinct."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _lookup(value, mapping):
    """Return (found, mapped_value) for a value looked up in mapping.

    Unhashable values can never be keys, so they are reported as not found.
    """
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, None


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN values")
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
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not an int or float (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("create_adder requires an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a new list with the first occurrence of each element, preserving order.

    Works with unhashable elements (e.g. lists or dicts) through equality checks.

    Raises:
        TypeError: if data is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique requires a list or tuple")
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - If data equals target, replacement is returned in its place.
    - Lists and tuples are processed element by element.
    - Dict values are processed; keys are left untouched.
    - Any other value is returned unchanged.

    Returns the same kind of structure as data.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping {old_value: new_value}.

    Each element is replaced in a single pass, so replacement values are
    never re-mapped. Lists, tuples, and dict values are processed recursively;
    dict keys are left untouched.

    Returns the same kind of structure as data.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires a dict as mapping")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    found, mapped = _lookup(data, mapping)
    if found:
        return mapped
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    return data
