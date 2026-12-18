"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement, and batch mapping
and replacement over lists, dicts, tuples, and single values.
"""

from numbers import Real

_GROUP_KEY_TYPES = (tuple, frozenset)


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equals(a, b):
    """Safely compare two values for equality, returning a bool."""
    try:
        return bool(a == b)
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
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN values")
    return (a > b) - (a < b)


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = "adder_{}".format(n)
    adder.__doc__ = "Add {} to the given value.".format(n)
    return adder


def extract_unique(data):
    """Return a list of unique elements preserving first-occurrence order.

    Works for unhashable elements as well (falls back to equality checks).

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against collected results.
            if any(_equals(item, existing) for existing in result):
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace occurrences of target with replacement.

    - If data equals target, replacement is returned.
    - Lists and tuples are processed element-wise (same kind is returned).
    - Dicts have their values processed (keys are kept, same kind is returned).
    - Other single values are returned unchanged unless they equal target.

    The original data structure is not modified.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _flatten_mapping(mapping):
    """Expand a mapping whose keys may be groups into a flat lookup dict.

    A tuple or frozenset key is treated as a group: every member of the group
    maps to the associated value. Other keys map directly.
    """
    flat = {}
    for key, value in mapping.items():
        if isinstance(key, _GROUP_KEY_TYPES):
            for member in key:
                flat[member] = value
        else:
            flat[key] = value
    return flat


def _lookup(flat, item):
    """Return (found, value) for item in flat, tolerating unhashable items."""
    try:
        if item in flat:
            return True, flat[item]
    except TypeError:
        pass
    return False, None


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    mapping is a dict. Each key is either a single value (mapped to its value)
    or a tuple/frozenset group whose members all map to the associated value.

    Structure handling mirrors recursive_replace: lists, tuples and dict values
    are processed recursively and the same kind is returned; single values are
    replaced when found in the mapping and returned unchanged otherwise.

    Raises:
        TypeError: if mapping is not a dict or contains unhashable group members.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    try:
        flat = _flatten_mapping(mapping)
    except TypeError as exc:
        raise TypeError("mapping group members must be hashable") from exc

    def _apply(item):
        found, value = _lookup(flat, item)
        if found:
            return value
        if isinstance(item, dict):
            return {key: _apply(value) for key, value in item.items()}
        if isinstance(item, list):
            return [_apply(element) for element in item]
        if isinstance(item, tuple):
            return tuple(_apply(element) for element in item)
        return item

    return _apply(data)
