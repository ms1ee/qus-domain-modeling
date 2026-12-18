"""Data processing utilities for the localized data processing platform.

Public API (see the project Interface section):
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from collections import Counter
from numbers import Real
from typing import Any, Callable, Dict, Hashable, Iterable, List, Tuple


def _check_real(value: Any, name: str) -> None:
    """Raise TypeError/ValueError if value is not a usable real number."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if isinstance(value, float) and value != value:  # NaN check
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data: Iterable[Any], condition: Callable[[Any], Any]) -> List[Any]:
    """Return a new list containing only the items for which condition(item) is truthy.

    Original order is preserved. The input is not modified.
    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n: Real) -> Callable[[Any], Any]:
    """Create and return a function that adds the fixed value n to its argument."""
    _check_real(n, "n")

    def adder(x: Any) -> Any:
        """Return x + n."""
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def _occurrence_count(item: Any, items: List[Any]) -> int:
    """Count how many elements of items are the same object as, or equal to, item."""
    count = 0
    for other in items:
        if other is item:
            count += 1
        else:
            try:
                if bool(other == item):
                    count += 1
            except Exception:
                pass
    return count


def extract_unique(data: Iterable[Any]) -> List[Any]:
    """Return the elements that occur exactly once in data, keeping original order.

    An element occurs in data if it is the same object as, or compares equal to,
    the element being checked. Hashable elements are counted with a hash-based
    Counter; unhashable elements fall back to direct comparison.
    Raises TypeError if data is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # At least one element is unhashable; use direct comparison.
        return [item for item in items if _occurrence_count(item, items) == 1]


def _safe_equal(value: Any, target: Any) -> bool:
    """Equality check that never raises and always returns a bool."""
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Recursively replace every occurrence of target inside data.

    - If a node equals target, it is replaced by replacement.
    - A list returns a new list with its elements processed.
    - A tuple returns a new tuple with its elements processed.
    - A dict returns a new dict whose values are processed (keys are kept).
    - Any other single value is returned as-is unless it equals target.

    The returned object has the same kind as the input.
    """
    if _safe_equal(data, target):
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


def _lookup(value: Any, mapping: Dict[Hashable, Any]) -> Tuple[bool, Any]:
    """Return (found, new_value) for value looked up in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        # Unhashable values cannot be mapping keys.
        pass
    return False, None


def _batch_process(data: Any, mapping: Dict[Hashable, Any]) -> Any:
    found, new_value = _lookup(data, mapping)
    if found:
        return new_value
    if isinstance(data, list):
        return [_batch_process(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_process(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_process(value, mapping) for key, value in data.items()}
    return data


def batch_map_replace(data: Any, mapping: Dict[Hashable, Any]) -> Any:
    """Replace many values at once using a mapping of old -> new.

    - A single value is replaced if it is a key of mapping, otherwise returned as-is.
    - A list returns a new list with each element mapped (nested containers included).
    - A tuple returns a new tuple with each element mapped.
    - A dict returns a new dict whose values are mapped (keys are kept).

    Raises TypeError if mapping is not a dict.
    The returned object has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_process(data, mapping)
