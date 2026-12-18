"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

from typing import Any, Callable, Dict, Hashable, Iterable, List


_SENTINEL = object()


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN (no ordering is defined).
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError(
            f"compare_numbers expects int or float arguments, got "
            f"{type(a).__name__} and {type(b).__name__}"
        )
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], bool]) -> List:
    """Return a new list containing the items for which condition(item) is truthy.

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


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder expects a number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def _lookup_key(value: Any, mapping_keys: Dict) -> Any:
    """Return the matching key of mapping for value, or _SENTINEL if none."""
    try:
        if value in mapping_keys:
            return value
    except TypeError:
        # Unhashable values cannot be mapping keys.
        return _SENTINEL
    return _SENTINEL


def extract_unique(data: Iterable) -> List:
    """Return unique elements of data, preserving first-occurrence order.

    Works with unhashable elements (such as dicts or lists) by falling back
    to equality comparison.

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    seen_hashable = set()
    seen_unhashable: List[Any] = []
    result: List[Any] = []
    for item in iterator:
        if isinstance(item, Hashable) and _is_hashable(item):
            if item not in seen_hashable:
                seen_hashable.add(item)
                result.append(item)
        else:
            if item not in seen_unhashable:
                seen_unhashable.append(item)
                result.append(item)
    return result


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _same_element(value: Any, target: Any) -> bool:
    """Strict match: same type and equal value (so 1 does not match True)."""
    if type(value) is not type(target):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a new list with replaced elements
    - tuple -> returns a new tuple with replaced elements
    - dict  -> returns a new dict; values are processed, keys are kept as-is
    - other -> returns replacement if it matches target, otherwise the value

    The original data structure is not modified.
    """
    if _same_element(data, target):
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


def batch_map_replace(data, mapping: Dict):
    """Replace elements of data according to mapping (old -> new) in one pass.

    - list  -> returns a new list
    - tuple -> returns a new tuple
    - dict  -> returns a new dict; values are processed, keys are kept as-is
    - other -> returns mapping[value] if present, otherwise the value

    Mapping replacements are applied once; replaced values are not re-mapped.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping: Dict):
    key = _lookup_key(data, mapping)
    if key is not _SENTINEL and type(key) is type(data):
        return mapping[key]
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key_: _batch_map(value, mapping) for key_, value in data.items()}
    return data
