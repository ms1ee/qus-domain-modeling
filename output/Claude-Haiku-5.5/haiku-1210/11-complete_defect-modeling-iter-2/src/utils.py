"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from collections.abc import Mapping


def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same_value(value, target):
    """Equality check that does not treat booleans as integers (and vice versa)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _replace_in_structure(data, lookup):
    """Walk a list/tuple/dict structure and replace leaf values.

    ``lookup(value)`` must return a ``(found, new_value)`` tuple. Container
    values (list, tuple, dict) are traversed rather than compared. Dict keys
    are left untouched; only dict values are processed. The returned object
    has the same container kind as the input.
    """
    if isinstance(data, list):
        return [_replace_in_structure(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_in_structure(item, lookup) for item in data)
    if isinstance(data, dict):
        return {key: _replace_in_structure(value, lookup) for key, value in data.items()}
    found, new_value = lookup(data)
    return new_value if found else data


def _mapping_lookup(mapping):
    """Build a lookup function backed by a mapping (unhashable values are kept)."""

    def lookup(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable values cannot be keys of the mapping.
            pass
        return False, value

    return lookup


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two numeric values (int or float, not bool)")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of ``data`` for which ``condition`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create a function that adds ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not an int or float (bool is rejected).
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float (not bool)")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder argument must be an int or float (not bool)")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each distinct element, preserving order.

    Hashable elements are compared via hashing/equality; unhashable elements
    (such as lists or dicts) are compared with equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    seen_hashable = set()
    seen_unhashable = []
    result = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every leaf value equal to ``target`` with ``replacement``.

    ``data`` may be a list, a tuple, a dict (only its values are processed) or a
    single value. The returned object has the same kind as the input.
    """

    def lookup(value):
        if _same_value(value, target):
            return True, replacement
        return False, value

    return _replace_in_structure(data, lookup)


def batch_map_replace(data, mapping):
    """Replace every leaf value found as a key of ``mapping`` with its mapped value.

    All replacements are applied in a single pass, so mapped values are never
    replaced again. ``mapping`` may be a Mapping or an iterable of (old, new) pairs.
    ``data`` may be a list, a tuple, a dict (only its values are processed) or a
    single value. The returned object has the same kind as the input.

    Raises:
        TypeError: if ``mapping`` cannot be interpreted as a mapping.
    """
    if not isinstance(mapping, Mapping):
        try:
            mapping = dict(mapping)
        except (TypeError, ValueError) as exc:
            raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc

    return _replace_in_structure(data, _mapping_lookup(mapping))
