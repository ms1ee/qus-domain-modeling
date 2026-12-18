"""Core data processing functions.

All functions are implemented with the Python standard library only.
"""

import numbers
from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _same(a: Any, b: Any) -> bool:
    """Equality that does not treat booleans as equal to integers."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    return a == b


def _hash_key(value: Any) -> tuple:
    """Hashable lookup key that keeps booleans distinct from integers."""
    return (isinstance(value, bool), value)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number (bool excluded).
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Any, condition: Callable[[Any], bool]) -> List[Any]:
    """Return a new list with only the items for which ``condition`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)) and False:
        raise TypeError("data must be an iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x: Any) -> Any:
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data: Any) -> List[Any]:
    """Return unique elements of ``data`` in first-occurrence order.

    Works with hashable and unhashable elements (unhashable elements are
    compared with ``==``).
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == prev for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Replace every occurrence of ``target`` inside nested data.

    - list: a new list is returned with each element processed recursively.
    - dict: a new dict is returned; keys are kept, values are processed recursively.
    - any other value: returns ``replacement`` if it equals ``target``, else the value.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _same(data, target):
        return replacement
    return data


def _build_mapping_table(mapping: Any):
    """Flatten a mapping into a lookup table.

    A mapping key may be a single value or a group (list, tuple, set or
    frozenset) of values; every member of the group maps to the dict value.
    Returns (hashable_table, unhashable_pairs).
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    table: Dict[Any, Any] = {}
    pairs: List[tuple] = []
    for key, new_value in mapping.items():
        if isinstance(key, (list, tuple, set, frozenset)):
            olds = list(key)
        else:
            olds = [key]
        for old in olds:
            try:
                table[_hash_key(old)] = new_value
            except TypeError:
                pairs.append((old, new_value))
    return table, pairs


def _lookup(value: Any, table: Dict[Any, Any], pairs: List[tuple]):
    """Return (found, new_value) for ``value`` using the mapping table."""
    try:
        key = _hash_key(value)
        if key in table:
            return True, table[key]
    except TypeError:
        pass
    for old, new_value in pairs:
        if _same(value, old):
            return True, new_value
    return False, None


def _batch_apply(data: Any, table: Dict[Any, Any], pairs: List[tuple]) -> Any:
    if isinstance(data, list):
        return [_batch_apply(item, table, pairs) for item in data]
    if isinstance(data, dict):
        return {key: _batch_apply(value, table, pairs) for key, value in data.items()}
    found, new_value = _lookup(data, table, pairs)
    return new_value if found else data


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Map and replace many elements in one pass.

    ``mapping`` is a dict ``{old: new}``. A key may also be a group
    (list, tuple, set or frozenset) of old values that all map to the same new
    value, e.g. ``{("a", "b"): "x"}``. Replacements are applied in a single
    pass, so a replaced value is never replaced again.

    - list: returns a new list with each element mapped recursively.
    - dict: returns a new dict; keys are kept, values are mapped recursively.
    - single value: returns the mapped value, or the value itself if unmapped.
    """
    table, pairs = _build_mapping_table(mapping)
    return _batch_apply(data, table, pairs)
