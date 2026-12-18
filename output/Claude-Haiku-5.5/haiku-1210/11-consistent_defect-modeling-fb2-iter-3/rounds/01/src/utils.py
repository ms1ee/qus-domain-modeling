"""Core data processing utilities.

Provides the Data Processing Module functions:
    - compare_numbers: universal numeric comparison returning -1 / 0 / 1
    - filter_data: condition-based filtering of data lists
    - create_adder: dynamically generated addition functions
    - extract_unique: elements occurring exactly once, original order kept
    - recursive_replace: recursive replacement inside nested structures
    - batch_map_replace: batch mapping and replacement for element groups
"""

import math
import numbers
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

_GROUP_TYPES = (list, tuple, set, frozenset)


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _ensure_iterable(data: Any) -> Iterable:
    """Validate that data is a non-string, non-mapping iterable."""
    if isinstance(data, (str, bytes, dict)):
        raise TypeError(
            f"expected a list-like collection, got {type(data).__name__}"
        )
    if not isinstance(data, Iterable):
        raise TypeError(
            f"expected a list-like collection, got {type(data).__name__}"
        )
    return data


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    for value in (a, b):
        if not _is_number(value):
            raise TypeError(
                f"compare_numbers requires numbers, got {type(value).__name__}"
            )
        if value != value:  # NaN check
            raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Any, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which condition is truthy.

    The condition defines the items to retain. To drop the items that meet a
    criterion (e.g. noisy log lines), pass a condition that returns the
    negation of that criterion.
    Raises TypeError if condition is not callable or data is not list-like.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _ensure_iterable(data)
    return [item for item in items if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function add(x) that returns x + n.

    Raises TypeError if n is not a number.
    """
    if not _is_number(n):
        raise TypeError(f"create_adder requires a number, got {type(n).__name__}")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Any) -> list:
    """Return the elements that occur exactly once, preserving original order.

    Elements that appear two or more times are removed entirely.
    Occurrences are compared by both type and value, so values that are equal
    but of different types (e.g. 1, 1.0 and True) are distinct elements.
    Unhashable elements are supported through an equality-based fallback.
    """
    items = list(_ensure_iterable(data))
    try:
        counts = Counter((type(item), item) for item in items)
        return [item for item in items if counts[(type(item), item)] == 1]
    except TypeError:
        return [
            item
            for item in items
            if sum(
                1
                for other in items
                if type(other) is type(item) and other == item
            ) == 1
        ]


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace elements equal to ``target`` with ``replacement``.

    - A value equal to ``target`` is replaced, at any nesting depth.
    - Lists, tuples and dicts are traversed recursively; dict values are
      processed while dict keys are left unchanged.
    - The returned object has the same kind as the input (list -> list,
      tuple -> tuple, dict -> dict, single value -> single value).
    The input object is not modified.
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


def _safe_equal(left: Any, right: Any) -> bool:
    """Equality check that never raises and always returns a bool."""
    try:
        return bool(left == right)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def _build_lookup(mapping: Any) -> dict:
    """Flatten a mapping whose keys may be element groups into a lookup table.

    A key that is a list, tuple, set or frozenset denotes a group: every
    member of the group maps to the associated value. Other keys map
    directly. Conflicting replacements for the same element raise ValueError.
    """
    if not isinstance(mapping, dict):
        raise TypeError(
            f"mapping must be a dict, got {type(mapping).__name__}"
        )
    lookup: dict = {}

    def _register(element: Any, new_value: Any) -> None:
        if element in lookup and not _safe_equal(lookup[element], new_value):
            raise ValueError(
                f"conflicting replacements for element {element!r}: "
                f"{lookup[element]!r} vs {new_value!r}"
            )
        lookup[element] = new_value

    for key, new_value in mapping.items():
        if isinstance(key, _GROUP_TYPES):
            for element in key:
                _register(element, new_value)
        else:
            _register(key, new_value)
    return lookup


def _map_value(value: Any, lookup: dict) -> Any:
    """Return the mapped replacement for value, or value itself if unmapped."""
    try:
        if value in lookup:
            return lookup[value]
    except TypeError:
        # Unhashable values cannot be keys of the lookup table.
        pass
    return value


def batch_map_replace(data: Any, mapping: dict) -> Any:
    """Batch-map elements of data according to mapping.

    ``mapping`` is a dict. Each key is either a single element to replace
    (its value is the replacement) or a group (list/tuple/set/frozenset) of
    elements that all share the replacement given by the value.

    - list / tuple: each element is mapped; the same kind is returned.
    - dict: each value is mapped; keys are unchanged.
    - single value: returned mapped if it is in the mapping, else unchanged.

    Mapping is applied once per element (not recursively).
    Raises TypeError for a non-dict mapping and ValueError for conflicting
    group definitions.
    """
    lookup = _build_lookup(mapping)
    if isinstance(data, list):
        return [_map_value(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, lookup) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, lookup) for key, value in data.items()}
    return _map_value(data, lookup)
