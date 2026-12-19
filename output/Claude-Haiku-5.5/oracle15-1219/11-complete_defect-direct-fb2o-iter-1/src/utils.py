"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from collections.abc import Iterable
from numbers import Real

_GROUP_TYPES = (list, tuple, set, frozenset)


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_plain_iterable(value):
    """Return True for iterables that are not strings or bytes."""
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes))


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects real numbers (int or float)")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy.

    Raises TypeError if data is not an iterable (strings/bytes are rejected)
    or if condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not _is_plain_iterable(data):
        raise TypeError("data must be an iterable such as a list or tuple")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its numeric argument.

    Raises TypeError if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number (int or float)")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a real number (int or float)")
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the given number.".format(n)
    return adder


def extract_unique(data):
    """Return a list of unique elements from data, keeping first-occurrence order.

    Works with hashable and unhashable elements. Raises TypeError if data
    is not an iterable (strings/bytes are rejected).
    """
    if not _is_plain_iterable(data):
        raise TypeError("data must be an iterable such as a list or tuple")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _safe_equal(value, target):
    """Equality test that never raises and keeps booleans distinct from numbers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - dict: values are processed recursively, keys are left unchanged.
    - list / tuple: elements are processed recursively; the same kind is returned.
    - any other value: returned as replacement if it equals target, else unchanged.

    The input is not modified; a new structure is returned.
    """
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _safe_equal(data, target):
        return replacement
    return data


def _build_lookup(mapping):
    """Build a flat lookup table from a mapping.

    Keys may be single elements or groups (list, tuple, set, frozenset) of
    elements that all map to the same replacement value.
    Raises TypeError if mapping is not a dict, ValueError if an element
    appears in more than one group.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    lookup = {}
    for key, value in mapping.items():
        members = key if isinstance(key, _GROUP_TYPES) else (key,)
        for member in members:
            try:
                already = member in lookup
            except TypeError:
                raise TypeError("mapping elements must be hashable: {!r}".format(member))
            if already:
                raise ValueError("element {!r} is mapped more than once".format(member))
            lookup[member] = value
    return lookup


def _map_scalar(value, lookup):
    """Return the mapped replacement for value, or value itself if not mapped."""
    try:
        if value in lookup:
            return lookup[value]
    except TypeError:
        # Unhashable values cannot be keys of the lookup table.
        pass
    return value


def _apply_mapping(data, lookup):
    if isinstance(data, dict):
        return {key: _apply_mapping(value, lookup) for key, value in data.items()}
    if isinstance(data, list):
        return [_apply_mapping(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_apply_mapping(item, lookup) for item in data)
    return _map_scalar(data, lookup)


def batch_map_replace(data, mapping):
    """Replace many elements in one pass according to mapping.

    mapping is a dict of {old: new} pairs. A key that is a list, tuple, set
    or frozenset denotes a group: all its members are replaced by the same
    value, e.g. {("a", "b"): "x"} maps both "a" and "b" to "x".

    Replacements are applied in a single pass (no chaining). Lists and
    tuples are processed recursively, dict values are processed while keys
    are kept, and a single value is returned mapped or unchanged. The input
    is not modified.
    """
    lookup = _build_lookup(mapping)
    return _apply_mapping(data, lookup)
