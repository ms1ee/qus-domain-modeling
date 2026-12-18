"""Data processing utilities.

Functional modules:
    - compare_numbers: universal numeric comparison returning -1 / 0 / 1.
    - filter_data: keep the items for which a condition function is truthy.
    - create_adder: generate an addition function bound to a fixed addend.
    - extract_unique: elements that occur exactly once, in original order.
    - recursive_replace: replace a target element in nested structures.
    - batch_map_replace: apply a batch old->new mapping to elements.
"""

import numbers
from collections import Counter
from collections.abc import Mapping
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_comparable_number(value: Any) -> bool:
    """Return True for numbers that support ordering (int, float, Fraction, Decimal, ...).

    Booleans and complex numbers are excluded.
    """
    if isinstance(value, bool) or isinstance(value, numbers.Complex) and not isinstance(value, numbers.Real):
        if not (isinstance(value, numbers.Real) or _is_decimal(value)):
            return False
    if isinstance(value, bool):
        return False
    return isinstance(value, numbers.Real) or _is_decimal(value)


def _is_decimal(value: Any) -> bool:
    try:
        from decimal import Decimal
    except ImportError:  # pragma: no cover
        return False
    return isinstance(value, Decimal)


def _is_nan(value: Any) -> bool:
    try:
        return bool(value != value)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Accepts int, float, Fraction, Decimal and other ordered real-number types.
    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a supported number.
        ValueError: if either argument is NaN.
    """
    if not _is_comparable_number(a) or not _is_comparable_number(b):
        raise TypeError("compare_numbers requires two real numbers")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires a list or tuple")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number, or if the generated
            function is called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("addend must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder argument must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.addend = n
    return adder


def extract_unique(data) -> list:
    """Return the elements that occur exactly once in ``data``, keeping original order.

    Raises:
        TypeError: if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique requires a list or tuple")
    items = list(data)
    try:
        counts = Counter(items)
        return [x for x in items if counts[x] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [x for x in items if sum(1 for y in items if y == x) == 1]


def _matches(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans and integers as interchangeable."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _map_structure(data: Any, leaf_fn: Callable[[Any], Any]) -> Any:
    """Recursively apply ``leaf_fn`` to every non-container value.

    Lists and tuples keep their kind; dicts keep their keys and have their
    values processed. Containers themselves are never passed to ``leaf_fn``.
    """
    if isinstance(data, list):
        return [_map_structure(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_structure(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _map_structure(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, a dict (whose values are processed, keys are kept),
    or a single value. Nested elements are checked against ``target`` before
    being traversed, so a container element equal to ``target`` is replaced as
    a whole. The top-level container itself is never matched; its elements or
    values are processed. The return value has the same kind as ``data``.
    """

    def walk(value: Any) -> Any:
        if _matches(value, target):
            return replacement
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(walk(item) for item in value)
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        return value

    if isinstance(data, list):
        return [walk(item) for item in data]
    if isinstance(data, tuple):
        return tuple(walk(item) for item in data)
    if isinstance(data, dict):
        return {key: walk(item) for key, item in data.items()}
    return replacement if _matches(data, target) else data


def batch_map_replace(data, mapping: Mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` maps old values to new values. Each element is replaced at most
    once, so replacement results are never chained. ``data`` may be a list, a
    dict (whose values are processed, keys are kept), or a single value. The
    return value has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a Mapping (dict-like)")
    pairs = list(mapping.items())

    def leaf(value):
        for old, new in pairs:
            if _matches(value, old):
                return new
        return value

    return _map_structure(data, leaf)
