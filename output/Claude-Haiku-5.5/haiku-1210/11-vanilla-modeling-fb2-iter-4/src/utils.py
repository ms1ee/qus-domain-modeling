"""Data processing module.

Provides the following functions:

* compare_numbers(a, b)                      -> -1 / 0 / 1
* filter_data(data, condition)               -> list
* create_adder(n)                            -> callable(x)
* extract_unique(data)                       -> list
* recursive_replace(data, target, replacement)
* batch_map_replace(data, mapping)
"""

import numbers
from collections.abc import Iterable, Mapping
from typing import Any, Callable, Dict, List, Tuple

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_real_number(value: Any) -> bool:
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _ensure_collection(data: Any, name: str = "data") -> None:
    """Raise TypeError if data is not a non-string iterable."""
    if isinstance(data, (str, bytes)) or not isinstance(data, Iterable):
        raise TypeError(f"{name} must be an iterable collection (not str or bytes)")


def _hash_key(value: Any) -> Tuple[str, Any]:
    """Build a hash key that keeps booleans distinct from integers."""
    if isinstance(value, bool):
        return ("bool", value)
    return ("value", value)


def _matches(value: Any, target: Any) -> bool:
    """Equality check that does not confuse booleans with integers."""
    if isinstance(value, bool) or isinstance(target, bool):
        return type(value) is type(target) and value == target
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not a collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    _ensure_collection(data)
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder requires a real numeric argument")

    def adder(x):
        if not _is_real_number(x):
            raise TypeError("adder requires a real numeric argument")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the argument."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of ``data`` in first-occurrence order.

    Works for hashable and unhashable elements alike.

    Raises:
        TypeError: if ``data`` is not a collection.
    """
    _ensure_collection(data)
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    result: List[Any] = []
    for item in data:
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


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` inside a nested structure.

    * list / tuple / dict containers are traversed recursively and the same
      kind of container is returned (dict keys are kept, dict values are
      processed).
    * Any node equal to ``target`` is replaced by ``replacement`` (the
      replacement itself is not traversed further).
    * Other values are returned unchanged.
    """
    if _matches(data, target):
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


def _build_lookup(mapping) -> Tuple[Dict[Any, Any], List[Tuple[Any, Any]]]:
    """Normalize a mapping into a hash lookup plus a list of unhashable pairs."""
    if isinstance(mapping, Mapping):
        pairs = list(mapping.items())
    elif isinstance(mapping, Iterable) and not isinstance(mapping, (str, bytes)):
        pairs = []
        for item in mapping:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise ValueError("mapping pairs must be (old, new) 2-element sequences")
            pairs.append((item[0], item[1]))
    else:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")

    lookup: Dict[Any, Any] = {}
    unhashable: List[Tuple[Any, Any]] = []
    for old, new in pairs:
        try:
            lookup[_hash_key(old)] = new
        except TypeError:
            unhashable.append((old, new))
    return lookup, unhashable


def _replace_mapped(value, lookup, unhashable) -> Tuple[bool, Any]:
    """Return (found, new_value) for a single node."""
    try:
        key = _hash_key(value)
        if key in lookup:
            return True, lookup[key]
    except TypeError:
        pass
    for old, new in unhashable:
        if _matches(value, old):
            return True, new
    return False, value


def _map_tree(value, lookup, unhashable):
    found, new_value = _replace_mapped(value, lookup, unhashable)
    if found:
        return new_value
    if isinstance(value, list):
        return [_map_tree(item, lookup, unhashable) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_tree(item, lookup, unhashable) for item in value)
    if isinstance(value, dict):
        return {k: _map_tree(v, lookup, unhashable) for k, v in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Batch-replace many elements at once using ``mapping`` (old -> new).

    ``mapping`` may be a dict or an iterable of ``(old, new)`` pairs.
    Each element is replaced at most once (no chained replacement).
    Containers (list, tuple, dict) are traversed recursively; dict keys are
    kept unchanged and dict values are processed.

    Raises:
        TypeError: if ``mapping`` has an unsupported type.
        ValueError: if pair-style mapping items are malformed.
    """
    lookup, unhashable = _build_lookup(mapping)
    return _map_tree(data, lookup, unhashable)
