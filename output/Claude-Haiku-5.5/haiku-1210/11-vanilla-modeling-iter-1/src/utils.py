"""Data processing utilities (Functional Requirements, Data Processing Module).

Functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection (not str/bytes)")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("addend must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order.

    Works with unhashable elements too (falls back to equality comparison).
    Raises TypeError if ``data`` is not iterable (or is str/bytes).
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection (not str/bytes)")
    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against the result list.
            if any(item == existing for existing in result):
                continue
            result.append(item)
    return result


def _is_hashable(value):
    try:
        hash(value)
        return True
    except TypeError:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list  -> returns a new list with each element processed
    - tuple -> returns a new tuple with each element processed
    - dict  -> returns a new dict whose values are processed (keys are kept)
    - other -> returns ``replacement`` if equal to ``target``, otherwise the value

    The original input is not modified; the same container kind is returned.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if data == target:
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements found in ``mapping`` (a dict) across nested data.

    - list  -> returns a new list with each element mapped
    - tuple -> returns a new tuple with each element mapped
    - dict  -> returns a new dict whose values are mapped (keys are kept)
    - other -> returns ``mapping[value]`` if the value is a key, otherwise the value

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if _is_hashable(value) and value in mapping:
        return mapping[value]
    return value
