"""Data processing utilities.

Provides the core data processing functions of the platform:

* compare_numbers      - universal numeric comparison returning -1 / 0 / 1
* filter_data          - keep the items of a list for which a condition holds
* create_adder         - build an addition function with a fixed addend
* extract_unique       - elements occurring exactly once, original order kept
* recursive_replace    - replace a target value inside nested structures
* batch_map_replace    - apply a batch of value mappings in one pass
"""

import math
import numbers
from collections import Counter
from decimal import Decimal


def _check_number(value, name):
    if isinstance(value, (numbers.Real, Decimal)):
        return
    raise TypeError(f"{name} must be a number, got {type(value).__name__}")


def _to_list(data):
    if isinstance(data, (str, bytes)) or data is None:
        if isinstance(data, (str, bytes)):
            return list(data)
        raise TypeError("data must be an iterable, got NoneType")
    try:
        return list(data)
    except TypeError:
        raise TypeError(f"data must be an iterable, got {type(data).__name__}") from None


def _is_nan(value):
    try:
        return value != value
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a number.
        ValueError: if either argument is NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("cannot compare NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which ``condition(item)`` is true.

    The original data is not modified.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    items = _to_list(data)
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a number, or if the returned function
            receives a non-number argument.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in ``data``, preserving order.

    Works with hashable and unhashable elements.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    items = _to_list(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        occurrences = [sum(1 for other in items if other == item) for item in items]
        return [item for item, count in zip(items, occurrences) if count == 1]


def _matches(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    * A list, tuple or dict is traversed recursively; the result has the same kind.
    * For dicts, the values are processed (keys are kept unchanged).
    * Any other value equal to ``target`` is replaced by ``replacement``.
    * If a container itself equals ``target`` it is replaced as a whole.

    The input is not modified; a new structure is returned.
    """
    if _matches(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _apply_mapping(item, mapping):
    try:
        if item in mapping:
            return mapping[item]
    except TypeError:
        pass  # unhashable container: recurse into it below
    if isinstance(item, dict):
        return {key: _apply_mapping(value, mapping) for key, value in item.items()}
    if isinstance(item, list):
        return [_apply_mapping(element, mapping) for element in item]
    if isinstance(item, tuple):
        return tuple(_apply_mapping(element, mapping) for element in item)
    return item


def batch_map_replace(data, mapping):
    """Apply a batch mapping to ``data`` in a single pass.

    ``mapping`` is a dict whose keys are the elements to replace and whose values
    are their replacements. Keys are matched literally (tuples are ordinary keys).
    Replacements are not chained: a replaced value is not mapped again.

    ``data`` may be a single value, a list, a tuple or a dict (whose values are
    processed). The result has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _apply_mapping(data, mapping)
