"""Data processing utilities.

Public functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from typing import Any, Callable, Dict, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _safe_equal(a: Any, b: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects int or float arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects an int or float argument")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return unique elements of data, preserving first-occurrence order.

    Works for unhashable elements (e.g. lists or dicts) using equality.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result: List[Any] = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(_safe_equal(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, tuple, dict (values are processed, keys are kept)
    or a single value. The returned object has the same kind as data.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def _map_single(value, mapping: Dict[Any, Any]):
    """Map a single (non-container) value using the mapping dictionary."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: compare against keys by equality.
        for key, new_value in mapping.items():
            if _safe_equal(value, key):
                return new_value
    return value


def batch_map_replace(data, mapping):
    """Apply a batch mapping {old: new} to data.

    data may be a list, tuple, dict (values are processed, keys are kept)
    or a single value. Mapping is applied in a single pass, so replaced
    values are not replaced again. The returned object has the same kind
    as data.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old: new}")
    return _batch_map(data, mapping)


def _batch_map(data, mapping: Dict[Any, Any]):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    return _map_single(data, mapping)
