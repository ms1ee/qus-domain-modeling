"""Core data processing utilities.

Provides the functional modules of the platform:
  - compare_numbers: universal numeric comparator
  - filter_data: conditional filter
  - create_adder: dynamic adder generator
  - extract_unique: order-preserving unique element extractor
  - recursive_replace: recursive replacer for nested structures
  - batch_map_replace: batch mapper & replacer
"""

from numbers import Real
from typing import Any, Callable, Dict, List

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value: Any) -> bool:
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_number(value: Any, label: str) -> None:
    if not _is_number(value):
        raise TypeError(
            f"{label} must be a real number, got {type(value).__name__}"
        )


def _is_same_value(value: Any, target: Any) -> bool:
    """Equality check that does not treat booleans as equal to integers."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


def _transform_leaves(data: Any, leaf: Callable[[Any], Any]) -> Any:
    """Apply `leaf` to every non-container value, preserving container kinds.

    Lists, tuples and dict values are traversed recursively. Dict keys are
    left untouched.
    """
    if isinstance(data, list):
        return [_transform_leaves(item, leaf) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform_leaves(item, leaf) for item in data)
    if isinstance(data, dict):
        return {key: _transform_leaves(value, leaf) for key, value in data.items()}
    return leaf(data)


def compare_numbers(a, b) -> int:
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans rejected).
        ValueError: if either argument is NaN.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of `data` for which `condition(item)` is truthy.

    Raises:
        TypeError: if `data` is not a list/tuple or `condition` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list or tuple, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create a function that adds the fixed number `n` to its argument.

    Raises:
        TypeError: if `n` is not a real number, or the returned function is
            called with a non-real argument.
    """
    _check_number(n, "n")

    def adder(x):
        _check_number(x, "x")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the argument."
    return adder


def extract_unique(data) -> list:
    """Return the unique elements of `data`, keeping first-occurrence order.

    Unhashable elements are supported and compared by equality.

    Raises:
        TypeError: if `data` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"data must be a list or tuple, got {type(data).__name__}")
    result: List[Any] = []
    seen = set()
    for item in data:
        try:
            hash(item)
        except TypeError:
            if item not in result:
                result.append(item)
            continue
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every leaf equal to `target` with `replacement`, recursively.

    `data` may be a list, tuple, dict (values are processed, keys are not) or a
    single value. The same kind of container is returned. Containers themselves
    are never replaced; only leaf values are compared against `target`.
    Booleans are never considered equal to numbers.
    """
    return _transform_leaves(
        data,
        lambda value: replacement if _is_same_value(value, target) else value,
    )


def batch_map_replace(data, mapping: Dict[Any, Any]):
    """Map every leaf value found in `mapping` to its mapped value, recursively.

    `data` may be a list, tuple, dict (values are processed, keys are not) or a
    single value. Values not present in `mapping` are returned unchanged.

    Raises:
        TypeError: if `mapping` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # unhashable value cannot be a mapping key
            pass
        return value

    return _transform_leaves(data, leaf)
