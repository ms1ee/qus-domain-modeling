"""Data processing utilities.

Public API (see the PRD Interface section):

    compare_numbers(a, b)                      -> int
    filter_data(data, condition)               -> list
    create_adder(n)                            -> callable(x)
    extract_unique(data)                       -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers
from collections import Counter
from typing import Any, Callable, Iterable, List, Mapping


__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_real_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value: Any) -> bool:
    return value != value  # NaN is the only value not equal to itself


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (bool is rejected).
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("compare_numbers does not accept NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], bool]) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    The original input is not modified and the relative order is preserved.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (int, float, bool)):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def _same_element(a: Any, b: Any) -> bool:
    """Equality that also requires the same type (so 1, True and 1.0 differ)."""
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def extract_unique(data: Iterable[Any]) -> list:
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Elements are compared by type and value, so ``1``, ``True`` and ``1.0``
    are considered different elements. Unhashable elements are supported.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    items = list(data)  # raises TypeError for non-iterable input
    try:
        keys = [(type(x), x) for x in items]
        counts = Counter(keys)
        return [x for x, k in zip(items, keys) if counts[k] == 1]
    except TypeError:
        # Unhashable elements: count by type-aware equality.
        return [
            x for x in items
            if sum(1 for y in items if _same_element(x, y)) == 1
        ]


def _values_equal(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def _transform(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively apply ``leaf_fn`` to every non-container value.

    Lists, tuples and dictionaries are rebuilt with the same type; dictionary
    keys are left unchanged and only values are processed.
    """
    if isinstance(data, list):
        return [_transform(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - ``data`` may be a list, a tuple, a dict (only its values are processed,
      keys are preserved), or a single value.
    - Nested structures are processed to any depth.
    - The returned object has the same kind as the input.
    - The input is not modified.
    """

    def leaf(value: Any) -> Any:
        return replacement if _values_equal(value, target) else value

    return _transform(data, leaf)


def _lookup(value: Any, mapping: Mapping) -> tuple:
    """Return (found, mapped_value) for ``value`` in ``mapping``."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable value: it cannot be a mapping key.
        pass
    return False, value


def batch_map_replace(data: Any, mapping: Mapping) -> Any:
    """Replace many elements at once using a mapping of ``old -> new``.

    - ``mapping`` must be a dict-like object mapping original values to new values.
    - ``data`` may be a list, a tuple, a dict (only its values are processed),
      or a single value. Nested structures are processed recursively.
    - Replacement is single-pass: mapped values are not mapped again.
    - The returned object has the same kind as the input.
    - The input is not modified.

    Raises:
        TypeError: if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like Mapping")

    def leaf(value: Any) -> Any:
        found, new_value = _lookup(value, mapping)
        return new_value if found else value

    return _transform(data, leaf)
