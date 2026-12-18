"""Data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real
from typing import Any, Callable, Dict, Iterable, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]

# Sentinel meaning "no replacement applies to this value".
_MISSING = object()


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _matches(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans as integers (True != 1)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a: Real, b: Real) -> int:
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bools are rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments (bool is not accepted)")
    if a != a or b != b:  # NaN is the only value not equal to itself
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if data is not iterable or condition is not callable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("filter_data requires an iterable as data")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n: Real) -> Callable[[Any], Any]:
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number (bools are rejected).
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a real numeric argument (bool is not accepted)")

    def adder(x: Any) -> Any:
        return x + n

    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return the unique elements of data, preserving first-occurrence order.

    Works for hashable and unhashable elements; equality (==) defines uniqueness.

    Raises:
        TypeError: if data is not iterable.
    """
    if not isinstance(data, Iterable):
        raise TypeError("extract_unique requires an iterable")
    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def _transform(data: Any, lookup: Callable[[Any], Any]) -> Any:
    """Recursively rebuild data, replacing values for which lookup returns something other than _MISSING.

    Lists, tuples and dict values are traversed; dict keys are kept unchanged.
    The same container kind is returned.
    """
    replaced = lookup(data)
    if replaced is not _MISSING:
        return replaced
    if isinstance(data, dict):
        return {key: _transform(value, lookup) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, lookup) for item in data)
    return data


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target with replacement.

    Args:
        data: a list, a dict (values are processed, keys are kept) or a single value.
        target: the value to search for.
        replacement: the value to substitute.

    Returns:
        A new object of the same kind as data, with replacements applied.
        The original data is not modified.
    """

    def lookup(value: Any) -> Any:
        return replacement if _matches(value, target) else _MISSING

    return _transform(data, lookup)


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace many elements at once according to mapping (old value -> new value).

    Args:
        data: a list, a dict (values are processed, keys are kept) or a single value.
        mapping: a dict whose keys are the values to find and whose values are their replacements.

    Returns:
        A new object of the same kind as data, with all mapped elements replaced.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires a dict as mapping")

    def lookup(value: Any) -> Any:
        for old, new in mapping.items():
            if _matches(value, old):
                return new
        return _MISSING

    return _transform(data, lookup)
