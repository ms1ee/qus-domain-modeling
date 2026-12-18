"""Data processing utilities.

Provides the core data processing functions of the platform:

* compare_numbers        - numeric comparator
* filter_data            - conditional filter
* create_adder           - dynamic adder generator
* extract_unique         - unique list extractor (order preserving)
* recursive_replace      - recursive replacer for nested structures
* batch_map_replace      - batch mapper & replacer
"""

from collections.abc import Callable
from typing import Any, List, Tuple


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(value: Any, target: Any) -> bool:
    """Strict equality: values must have the same type and be equal."""
    try:
        return type(value) is type(target) and bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic __eq__
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool excluded).
        ValueError: if either argument is NaN.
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
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises:
        TypeError: if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data expects a list or tuple as data")
    if not callable(condition):
        raise TypeError("filter_data expects a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable:
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` or the value passed to the returned function
            is not an int or float (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("create_adder expects an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects an int or float")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of each unique element in ``data``,
    preserving the original order. Unhashable elements are supported.

    Raises:
        TypeError: if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique expects a list or tuple")

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to linear equality check.
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _apply_replacement(data: Any, lookup: Callable[[Any], Tuple[bool, Any]]) -> Any:
    """Recursively apply ``lookup`` to every value in ``data``.

    ``lookup(value)`` returns ``(found, new_value)``. The lookup is checked
    before descending into containers so that container targets can match.
    Lists and tuples are rebuilt as the same kind; dict values are processed
    while dict keys are kept unchanged.
    """
    found, new_value = lookup(data)
    if found:
        return new_value
    if isinstance(data, list):
        return [_apply_replacement(item, lookup) for item in data]
    if isinstance(data, tuple):
        return tuple(_apply_replacement(item, lookup) for item in data)
    if isinstance(data, dict):
        return {key: _apply_replacement(value, lookup) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be:
      * a list   -> a new list is returned with replacements applied recursively
      * a dict   -> a new dict is returned; values are processed recursively, keys kept
      * a tuple  -> a new tuple is returned with replacements applied recursively
      * a single value -> the replacement value if it matches, otherwise the value

    Matching is strict: a value matches ``target`` only if it has the same
    type and is equal to it (so ``1`` does not match ``True`` or ``1.0``).
    The input is not mutated.
    """
    return _apply_replacement(
        data,
        lambda value: (_same(value, target), replacement),
    )


def batch_map_replace(data, mapping):
    """Replace many elements at once according to ``mapping``.

    ``mapping`` is a dict of ``{old_value: new_value}``. Each element of
    ``data`` that matches an old value (same type and equal) is replaced by
    the corresponding new value; the first matching entry wins.

    ``data`` may be a list, a dict (values are processed, keys kept), a tuple,
    or a single value. The same kind of object is returned. Nested containers
    are processed recursively. The input is not mutated.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace expects a dict mapping")

    def lookup(value):
        for old, new in mapping.items():
            if _same(value, old):
                return True, new
        return False, None

    return _apply_replacement(data, lookup)
