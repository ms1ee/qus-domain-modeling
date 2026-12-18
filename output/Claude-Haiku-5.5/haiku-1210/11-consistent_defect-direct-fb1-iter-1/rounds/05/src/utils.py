"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping helpers.
"""

from collections import Counter
from typing import Any, Callable, Dict, Iterable, List


def compare_numbers(a: Any, b: Any) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if the arguments cannot be ordered against each other
            (raised naturally by Python's comparison operators).
    """
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> List[Any]:
    """Filter a data list with a custom condition.

    Items for which ``condition(item)`` is truthy meet the criteria and are
    retained, in order. Items that do not meet the criteria are dropped.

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
    return [item for item in items if condition(item)]


def create_adder(n: Any) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number ``n`` to its argument."""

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


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace ``target`` with ``replacement`` in nested structures.

    - A list returns a list with each element processed.
    - A tuple returns a tuple with each element processed.
    - A dict returns a dict whose values are processed (keys are kept).
    - Any other value is returned as-is unless it equals ``target``.
    """
    if data == target:
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _normalize_mapping(mapping: Any) -> Dict[Any, Any]:
    """Build a flat ``{old: new}`` dict from a mapping.

    ``mapping`` may be a dict or an iterable of ``(old, new)`` pairs. A key that
    is a tuple, set or frozenset denotes a group of elements that all map to the
    same new value; each member is expanded. The group key itself is also kept.
    """
    if mapping is None or isinstance(mapping, (str, bytes)):
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs")

    if isinstance(mapping, dict):
        pairs = list(mapping.items())
    else:
        try:
            pairs = []
            for pair in list(mapping):
                old, new = pair
                pairs.append((old, new))
        except (TypeError, ValueError) as exc:
            raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc

    result: Dict[Any, Any] = {}
    for old, new in pairs:
        if isinstance(old, (tuple, set, frozenset)):
            for member in old:
                result[member] = new
        result[old] = new
    return result


def batch_map_replace(data: Any, mapping: Any) -> Any:
    """Replace elements according to a batch mapping ``{old: new, ...}``.

    ``mapping`` may be a dict or an iterable of ``(old, new)`` pairs. A tuple,
    set or frozenset key groups several old elements that all map to ``new``.

    - A list returns a list with each element mapped.
    - A tuple returns a tuple with each element mapped.
    - A dict returns a dict whose values are mapped (keys are kept).
    - A single value is returned as its mapped value if present in the mapping,
      otherwise unchanged.

    Raises:
        TypeError: if ``mapping`` is neither a dict nor a pair iterable.
    """
    mapping_dict = _normalize_mapping(mapping)

    def _process(value: Any) -> Any:
        try:
            if value in mapping_dict:
                return mapping_dict[value]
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
