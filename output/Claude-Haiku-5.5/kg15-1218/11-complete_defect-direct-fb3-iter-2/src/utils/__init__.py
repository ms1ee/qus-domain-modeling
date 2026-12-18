"""Data processing utilities.

Public API:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_number(value, name):
    if not _is_number(value):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    _check_number(a, "a")
    _check_number(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of `data` for which `condition(item)` is truthy.

    Raises TypeError if `condition` is not callable or `data` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function that adds `n` to its single argument.

    Raises TypeError if `n` is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each distinct element, preserving order.

    Hashable elements are tracked with a set; unhashable elements are tracked by equality.
    Raises TypeError if `data` is not iterable.
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(item == seen for seen in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _process_value(value, leaf):
    """Apply `leaf` to a value; recurse into containers when no leaf match occurs.

    `leaf(v)` returns a tuple (matched, new_value).
    """
    matched, new_value = leaf(value)
    if matched:
        return new_value
    if isinstance(value, dict):
        return {k: _process_value(v, leaf) for k, v in value.items()}
    if isinstance(value, list):
        return [_process_value(v, leaf) for v in value]
    if isinstance(value, tuple):
        return tuple(_process_value(v, leaf) for v in value)
    return value


def _process(data, leaf):
    """Process top-level data.

    A list or dict is processed element-wise (dict keys are kept, dict values processed).
    Any other value is processed as a single value.
    """
    if isinstance(data, dict):
        return {k: _process_value(v, leaf) for k, v in data.items()}
    if isinstance(data, list):
        return [_process_value(v, leaf) for v in data]
    return _process_value(data, leaf)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to `target` with `replacement`.

    - list: returns a new list with elements processed recursively.
    - dict: returns a new dict whose values are processed recursively (keys unchanged).
    - tuple nested inside the structure is rebuilt as a tuple.
    - single value: returned as `replacement` if equal to `target`, otherwise unchanged.

    The original data is not modified. Replacement values are not recursed into.
    """

    def leaf(value):
        try:
            matched = bool(value == target)
        except Exception:
            matched = False
        return matched, replacement

    return _process(data, leaf)


def batch_map_replace(data, mapping):
    """Replace elements according to `mapping` (a dict of old -> new).

    - list: returns a new list with each element mapped if present in the mapping.
    - dict: returns a new dict whose values are mapped (keys unchanged).
    - single value: returned mapped if present in the mapping, otherwise unchanged.

    Unhashable values are never looked up in the mapping but containers are still traversed.
    Raises TypeError if `mapping` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            pass
        return False, None

    return _process(data, leaf)


__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
