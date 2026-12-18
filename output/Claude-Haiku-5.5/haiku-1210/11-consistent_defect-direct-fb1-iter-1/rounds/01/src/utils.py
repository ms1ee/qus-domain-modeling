"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping helpers.
"""

import math
import numbers
from collections import Counter
from typing import Any, Callable, Dict, Iterable, List


def _is_real_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> List[Any]:
    """Filter a data list with a custom condition.

    Items for which ``condition(item)`` is truthy meet the criteria and are
    dropped from the result. Items for which it is falsy are retained, in order.
    This suits data cleaning, e.g. ``filter_data(logs, is_noise)`` removes noise.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if not condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a real numeric argument")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return the elements occurring exactly once, preserving original order.

    Works for both hashable and unhashable elements.
    """
    if data is None:
        raise TypeError("data must be an iterable, not None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements: count using equality.
        occurrences = [sum(1 for other in items if other == item) for item in items]
        return [item for item, count in zip(items, occurrences) if count == 1]


def _same(a: Any, b: Any) -> bool:
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace ``target`` with ``replacement`` in nested structures.

    - A list returns a list with each element processed.
    - A tuple returns a tuple with each element processed.
    - A dict returns a dict whose values are processed (keys are kept).
    - Any other value is returned as-is unless it equals ``target``.
    """
    if _same(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace elements according to a batch mapping ``{old: new, ...}``.

    - A list returns a list with each element mapped.
    - A tuple returns a tuple with each element mapped.
    - A dict returns a dict whose values are mapped (keys are kept).
    - A single value is returned as its mapped value if present in the mapping,
      otherwise unchanged.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def _process(value: Any) -> Any:
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value: cannot be a mapping key, fall through.
            pass
        if isinstance(value, list):
            return [_process(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_process(item) for item in value)
        if isinstance(value, dict):
            return {key: _process(item) for key, item in value.items()}
        return value

    if isinstance(data, dict):
        return {key: _process(value) for key, value in data.items()}
    return _process(data)
