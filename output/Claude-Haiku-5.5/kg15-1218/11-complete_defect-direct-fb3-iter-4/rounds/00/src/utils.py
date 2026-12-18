"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equals(a, b):
    """Equality check that does not treat booleans as numbers (e.g. True != 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    return (a > b) - (a < b)


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number. The returned function
    raises TypeError if its argument is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each unique element of ``data``,
    preserving the original order.

    Hashable elements are tracked with a set; unhashable elements are tracked
    with a list using equality comparison.
    Raises TypeError if ``data`` is not iterable.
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
            if any(_equals(item, seen) for seen in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - If ``data`` is a list, each element is processed and a new list is returned.
    - If ``data`` is a dict, each value is processed (keys are kept) and a new dict is returned.
    - Otherwise ``data`` is a single value: it is replaced by ``replacement``
      when equal to ``target``, else returned unchanged.

    The input is not modified.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _lookup(value, mapping):
    """Return (found, new_value) for ``value`` in ``mapping``."""
    try:
        if value in mapping:
            return True, mapping[value]
        return False, None
    except TypeError:
        # Unhashable value: fall back to equality against hashable keys.
        for key, new_value in mapping.items():
            if _equals(value, key):
                return True, new_value
        return False, None


def _map_value(data, mapping):
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    found, new_value = _lookup(data, mapping)
    return new_value if found else data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict of old -> new values. Replacement is not chained:
    a replaced value is never looked up again.

    - list: returns a new list with each element mapped (nested lists/dicts are processed).
    - dict: returns a new dict with each value mapped (keys are kept).
    - single value: returns the mapped value, or the value itself if not in mapping.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
