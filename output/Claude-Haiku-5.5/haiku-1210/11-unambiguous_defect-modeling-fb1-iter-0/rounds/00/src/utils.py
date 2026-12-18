"""Core data processing utilities.

Provides:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import math
import numbers
from collections.abc import Iterable
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers (int/float/Fraction...), excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)


def _check_iterable(data: Any, name: str = "data") -> None:
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError(f"{name} must be a non-string iterable, got {type(data).__name__}")


def _same(a: Any, b: Any) -> bool:
    """Equality that does not confuse bool with int (True != 1 here)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numbers (int or float, not bool)")
    if _is_nan(a) or _is_nan(b):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable, condition: Callable[[Any], bool]) -> List:
    """Return a new list containing only the items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    _check_iterable(data)
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number (int or float, not bool)")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("adder argument must be a real number (int or float, not bool)")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the argument."
    return adder


def extract_unique(data: Iterable) -> List:
    """Return unique elements of ``data`` preserving first-occurrence order."""
    _check_iterable(data)
    result: List = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to linear equality check.
            if any(_same(item, existing) for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - If a (sub)value equals ``target`` it is replaced by ``replacement``.
    - Lists, tuples and dicts are traversed; dict keys are kept, dict values are processed.
    - The returned object has the same kind as the input.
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
    """Replace values according to ``mapping`` (old -> new), in a single pass.

    - Scalar values found as keys in ``mapping`` are replaced by their mapped value.
    - Lists, tuples and dicts are traversed recursively; dict keys are kept, dict values are processed.
    - The returned object has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(data: Any, mapping: Dict[Any, Any]) -> Any:
    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    try:
        if data in mapping:
            return mapping[data]
    except TypeError:
        # Unhashable scalar-like object cannot be a mapping key.
        pass
    return data
