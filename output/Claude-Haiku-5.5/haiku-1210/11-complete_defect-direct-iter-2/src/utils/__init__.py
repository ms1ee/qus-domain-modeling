"""Data processing utilities.

Public API:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy, preserving order.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a list-like iterable, not a string")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Return a function that adds ``n`` to its argument.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return a list of unique elements of ``data`` in first-occurrence order.

    Works with unhashable elements too (falls back to equality checks).
    Raises TypeError if ``data`` is not iterable.
    """
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a list-like iterable, not a string")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace occurrences of ``target`` with ``replacement``.

    - list / tuple: each element is processed; the same kind is returned.
    - dict: values are processed (keys are left unchanged); a dict is returned.
    - any other value: returned as ``replacement`` if equal to ``target``,
      otherwise returned unchanged.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if _equals(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace every element found as a key in ``mapping`` with its mapped value.

    - list / tuple: each element is processed; the same kind is returned.
    - dict: values are processed (keys are left unchanged); a dict is returned.
    - any other value: replaced via ``mapping`` if present, else unchanged.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        # Unhashable scalar-like value: search for an equal key.
        for key, value in mapping.items():
            if _equals(data, key):
                return value
    return data


def _equals(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False
