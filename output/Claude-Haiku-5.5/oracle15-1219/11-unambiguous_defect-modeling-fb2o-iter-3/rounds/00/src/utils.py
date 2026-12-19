"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from typing import Any, Callable, Dict, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if ``a < b``, 0 if ``a == b`` and 1 if ``a > b``.

    Raises:
        TypeError: if either argument is not an int or float.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires numeric arguments (int or float)")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Any, condition: Callable[[Any], Any]) -> list:
    """Return a new list containing only the items for which ``condition`` is truthy.

    Raises:
        TypeError: if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires data to be a list or tuple")
    if not callable(condition):
        raise TypeError("filter_data requires a callable condition")
    return [item for item in data if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not an int or float, or the returned function
            receives a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a numeric argument (int or float)")

    def adder(x: Any) -> Any:
        if not _is_number(x):
            raise TypeError("adder requires a numeric argument (int or float)")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data: Any) -> list:
    """Return the unique elements of ``data`` in order of first appearance.

    Works for hashable and unhashable elements (e.g. dicts or lists).

    Raises:
        TypeError: if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique requires data to be a list or tuple")

    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    Nested lists, tuples and dict values are processed; dict keys are kept.
    The return value has the same container kind as the input.
    A single (non-container) value is returned replaced or unchanged.
    """

    def _walk(item: Any) -> Any:
        if _equals(item, target):
            return replacement
        if isinstance(item, list):
            return [_walk(x) for x in item]
        if isinstance(item, tuple):
            return tuple(_walk(x) for x in item)
        if isinstance(item, dict):
            return {key: _walk(value) for key, value in item.items()}
        return item

    return _walk(data)


def batch_map_replace(data: Any, mapping: Dict[Any, Any]) -> Any:
    """Replace many elements at once using ``mapping`` (old value -> new value).

    Every element of ``data`` (recursively through lists, tuples and dict
    values) that is a key of ``mapping`` is replaced by the mapped value.
    Elements that are not keys are left untouched. Dict keys are kept.
    The return value has the same container kind as the input.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires mapping to be a dict")

    def _walk(item: Any) -> Any:
        found, mapped = _lookup(item, mapping)
        if found:
            return mapped
        if isinstance(item, list):
            return [_walk(x) for x in item]
        if isinstance(item, tuple):
            return tuple(_walk(x) for x in item)
        if isinstance(item, dict):
            return {key: _walk(value) for key, value in item.items()}
        return item

    return _walk(data)


def _equals(value: Any, target: Any) -> bool:
    """Equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive
        return False


def _lookup(value: Any, mapping: Dict[Any, Any]):
    """Return (found, mapped_value) for a value looked up in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values can never be keys of a dict.
        pass
    return False, None
