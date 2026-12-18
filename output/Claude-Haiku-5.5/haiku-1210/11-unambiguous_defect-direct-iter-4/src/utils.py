"""Data processing utilities.

Provides the core data processing functions described in the PRD:
numeric comparison, conditional filtering, dynamic adder generation,
unique extraction, recursive replacement and batch mapping/replacement.
"""

from collections.abc import Mapping
from numbers import Real
from typing import Any, Callable, Iterable, List, Tuple


def _is_real_number(value: Any) -> bool:
    """Return True if value is a real number (bool is excluded)."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equal(a: Any, b: Any) -> bool:
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if the comparison is undefined (e.g. NaN).
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    if a == b:
        return 0
    raise ValueError("comparison is undefined for the given numbers (NaN)")


def filter_data(data: Iterable, condition: Callable[[Any], bool]) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable) -> list:
    """Return the unique elements of data, preserving first-occurrence order.

    Hashable items are deduplicated via a set; unhashable items fall back to
    an equality-based linear check.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(_equal(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def _replace_in_structure(data: Any, matcher: Callable[[Any], Tuple[bool, Any]]) -> Any:
    """Walk a nested structure and replace leaf values reported by matcher.

    matcher(value) returns (found, replacement). Lists, tuples and dict values
    are processed recursively and new containers of the same kind are returned.
    Dict keys are left untouched.
    """
    if isinstance(data, list):
        return [_replace_in_structure(item, matcher) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_in_structure(item, matcher) for item in data)
    if isinstance(data, dict):
        return {key: _replace_in_structure(value, matcher) for key, value in data.items()}
    found, value = matcher(data)
    return value if found else data


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    data may be a list, a dict (only its values are processed, recursively)
    or a single value. The same kind of object is returned; the input is not
    modified. Nested lists/tuples/dicts are traversed at any depth.
    """

    def matcher(value):
        if _equal(value, target):
            return True, replacement
        return False, None

    return _replace_in_structure(data, matcher)


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (old -> new), in batch.

    data may be a list, a dict (only its values are processed, recursively)
    or a single value. The same kind of object is returned; the input is not
    modified.

    Raises:
        TypeError: if mapping is not a mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")

    def matcher(value):
        for old, new in mapping.items():
            if _equal(value, old):
                return True, new
        return False, None

    return _replace_in_structure(data, matcher)
