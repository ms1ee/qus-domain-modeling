"""Data processing utilities.

Provides the core data processing operations of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from collections import Counter
from numbers import Real
from typing import Any, Callable, Iterable, List, Mapping


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equal(a: Any, b: Any) -> bool:
    """Safe equality check that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _same_element(a: Any, b: Any) -> bool:
    """Two elements are the same only if they have the same type and equal values."""
    return type(a) is type(b) and _equal(a, b)


def _to_list(data: Any) -> List[Any]:
    """Convert an iterable (not str/bytes) into a list."""
    if isinstance(data, (str, bytes)):
        raise TypeError("data must be a list-like iterable, not a string or bytes")
    try:
        return list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc


def _iterable_to_list(data: Any) -> List[Any]:
    """Convert any iterable (including str and bytes) into a list."""
    try:
        return list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which condition(item) is truthy.

    The original input is not modified.
    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _to_list(data)
    return [item for item in items if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create and return a function add_n(x) that returns x + n.

    Raises TypeError if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("x must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable[Any]) -> list:
    """Return the elements that occur exactly once in data, keeping original order.

    Accepts any iterable, including strings (each character is an element).
    Elements are compared by type and value, so values of different types
    (for example 1 and True, or 1 and 1.0) are treated as distinct elements.
    Raises TypeError if data is not iterable.
    """
    items = _iterable_to_list(data)
    try:
        # Hashable fast path: key on (type, value) so that 1, True and 1.0 differ.
        counts = Counter((type(item), item) for item in items)
        return [item for item in items if counts[(type(item), item)] == 1]
    except TypeError:
        # Unhashable elements: fall back to quadratic type-and-equality counting.
        result = []
        for item in items:
            occurrences = sum(1 for other in items if _same_element(other, item))
            if occurrences == 1:
                result.append(item)
        return result


def _rebuild(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively rebuild nested lists/tuples/dicts, applying leaf_fn to non-container values.

    Dict keys are preserved; only values are processed. The returned object has
    the same container kind as the input.
    """
    if isinstance(data, dict):
        return {key: _rebuild(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_rebuild(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_rebuild(item, leaf_fn) for item in data)
    return leaf_fn(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (values are processed, keys are kept), a tuple,
    or a single value. The returned value has the same kind as the input.
    Nested structures are traversed to any depth.
    """

    def leaf(value: Any) -> Any:
        return replacement if _equal(value, target) else value

    return _rebuild(data, leaf)


def batch_map_replace(data: Any, mapping: Mapping[Any, Any]) -> Any:
    """Replace many elements at once using a mapping of old -> new values.

    Each element is looked up in mapping and replaced by its mapped value if
    present. Replacement is applied in a single pass, so mapped values are not
    chained. data may be a list, a dict (values are processed, keys are kept),
    a tuple, or a single value. The returned value has the same kind as the input.
    Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like mapping")

    def leaf(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value: fall back to equality scan below.
            pass
        for old, new in mapping.items():
            if _equal(value, old):
                return new
        return value

    return _rebuild(data, leaf)
