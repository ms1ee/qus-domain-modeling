"""Data processing utilities.

Provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.

Only the Python standard library is used.
"""

import math
import numbers


def _check_number(value, name):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"'{name}' must be a real number, got {type(value).__name__}")


def _matches(value, target):
    """Return True if value equals target.

    Booleans are compared strictly so that True/1 and False/0 are not
    confused. Comparison errors are treated as a non-match.
    """
    if isinstance(value, bool) or isinstance(target, bool):
        return isinstance(value, bool) and isinstance(target, bool) and value == target
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if math.isnan(a) or math.isnan(b):
        raise ValueError("NaN values cannot be compared")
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
        raise TypeError(f"'data' must be a list, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("'condition' must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return a list of unique elements preserving first-occurrence order.

    Hashable items are tracked with a set; unhashable items (e.g. lists,
    dicts) are compared by equality. Note that, as in Python equality,
    values such as 1 and 1.0 (or 1 and True) are considered duplicates.

    Raises:
        TypeError: if data is not a list/tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"'data' must be a list, got {type(data).__name__}")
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
    """Recursively replace every occurrence of target with replacement.

    - A list, tuple or dict is traversed recursively and a new container
      of the same kind is returned. For dicts, only values are processed.
    - Any other value equal to target is replaced by replacement.
    - The input is not modified.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _map_value(value, mapping):
    """Map a single value (recursing into containers) using mapping."""
    for old, new in mapping.items():
        if _matches(value, old):
            return new
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    Args:
        data: a list, tuple, dict (values are processed) or a single value.
        mapping: a dict whose keys are the elements to find and whose values
                 are their replacements. Replacements are not re-mapped, so
                 chained mappings (a->b, b->c) do not cascade.

    Returns:
        A value of the same kind as data.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"'mapping' must be a dict, got {type(mapping).__name__}")
    return _map_value(data, mapping)
