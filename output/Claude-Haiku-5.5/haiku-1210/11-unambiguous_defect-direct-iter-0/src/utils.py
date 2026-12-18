"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

import numbers


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not an iterable
            collection (strings, bytes and None are rejected).
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be a non-string iterable collection")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the given value.".format(n)
    return adder


def extract_unique(data):
    """Return a list of unique elements of ``data`` preserving first-occurrence order.

    Hashable elements are compared via hashing/equality; unhashable elements
    are compared via equality.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            hash(item)
        except TypeError:
            if item not in result:
                result.append(item)
            continue
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _same_value(value, target):
    """Return True when ``value`` has the same type as ``target`` and equals it."""
    if type(value) is not type(target):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` in ``data``.

    - A list/tuple is returned as a list/tuple of processed elements.
    - A dict is returned as a dict whose values are processed (keys are kept).
    - A single value equal to ``target`` (same type) is replaced by ``replacement``.
    - Any other value is returned unchanged.
    The returned object has the same kind as the input.
    """
    if _same_value(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _lookup(value, mapping):
    """Return (found, mapped_value) for ``value`` in ``mapping``."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, None


def _map_value(data, mapping):
    found, mapped = _lookup(data, mapping)
    if found:
        return mapped
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (old value -> new value).

    Replacements are applied in a single pass, so mapped values are never
    re-mapped. Structure rules match ``recursive_replace``: lists/tuples are
    processed element-wise, dict values are processed (keys are kept), and a
    single value is replaced if it is a key of ``mapping``.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
