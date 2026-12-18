"""Data processing utilities.

Provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any


def _is_number(value: Any) -> bool:
    """Return True for int/float values (bool is excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _matches(a: Any, b: Any) -> bool:
    """Equality that does not treat booleans as equal to numbers."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    return a == b


def _check_list(data: Any, func_name: str) -> None:
    if not isinstance(data, list):
        raise TypeError(f"{func_name} expects a list, got {type(data).__name__}")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Items that do not meet the criteria are dropped. The input is not modified.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"filter_data expects a list, got {type(data).__name__}")
    return [item for item in data if bool(condition(item))]


def create_adder(n) -> Callable:
    """Create a function ``add(x)`` that returns ``x + n``."""
    if not _is_number(n):
        raise TypeError("create_adder expects a numeric parameter")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a numeric argument")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def _hash_key(item: Any) -> tuple:
    """Hashable key that keeps booleans distinct from numbers (e.g. True vs 1)."""
    return (isinstance(item, bool), item)


def extract_unique(data) -> list:
    """Return the elements that occur exactly once, keeping original order.

    Accepts any iterable except strings/bytes (lists, tuples, sets, generators,
    ranges, ...). Booleans are kept distinct from numbers, so ``True`` and ``1``
    are treated as different elements. Unhashable elements are supported.
    Raises TypeError for None, numbers, or strings.
    """
    if data is None or isinstance(data, (str, bytes, bytearray)) or not isinstance(data, Iterable):
        raise TypeError(f"extract_unique expects an iterable, got {type(data).__name__}")
    items = list(data)
    try:
        counts = Counter(_hash_key(item) for item in items)
        return [item for item in items if counts[_hash_key(item)] == 1]
    except TypeError:
        # Unhashable elements: fall back to equality-based counting.
        return [
            item
            for item in items
            if sum(1 for other in items if _matches(other, item)) == 1
        ]


def _replace_item(item: Any, target: Any, replacement: Any) -> Any:
    if _matches(item, target):
        return replacement
    return recursive_replace(item, target, replacement)


def recursive_replace(data, target, replacement):
    """Recursively replace ``target`` with ``replacement``.

    - list / tuple: elements are processed; the same kind is returned.
    - dict: values are processed (keys are kept); a dict is returned.
    - any other value: returned as ``replacement`` if it equals ``target``,
      otherwise returned unchanged.
    """
    if isinstance(data, list):
        return [_replace_item(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_item(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: _replace_item(value, target, replacement)
            for key, value in data.items()
        }
    return replacement if _matches(data, target) else data


def _normalize_groups(mapping) -> list:
    """Turn a mapping (dict) or a sequence of mappings into a list of dict groups."""
    if isinstance(mapping, dict):
        return [mapping]
    if isinstance(mapping, (list, tuple)):
        groups = []
        for group in mapping:
            if not isinstance(group, dict):
                raise TypeError("each mapping group must be a dict")
            groups.append(group)
        return groups
    raise TypeError("mapping must be a dict or a list of dicts")


def _lookup(value: Any, group: dict) -> Any:
    try:
        if value in group:
            return group[value]
    except TypeError:
        # Unhashable value: compare by equality.
        for key, replacement in group.items():
            if _matches(value, key):
                return replacement
    return value


def _map_once(data: Any, group: dict) -> Any:
    if isinstance(data, list):
        return [_map_once(item, group) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_once(item, group) for item in data)
    if isinstance(data, dict):
        return {key: _map_once(value, group) for key, value in data.items()}
    return _lookup(data, group)


def batch_map_replace(data, mapping):
    """Apply one or more mapping groups to ``data``.

    ``mapping`` is either a dict ``{old: new}`` (a single group) or a list of
    such dicts (multiple groups, applied in order). Within a group every
    element is looked up once, so replacements do not cascade inside a group.
    Containers (list, tuple, dict values) are processed recursively and the
    same kind is returned.
    """
    result = data
    for group in _normalize_groups(mapping):
        result = _map_once(result, group)
    return result
