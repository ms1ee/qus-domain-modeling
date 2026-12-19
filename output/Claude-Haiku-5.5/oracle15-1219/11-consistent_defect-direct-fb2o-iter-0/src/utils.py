"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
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


def _ensure_iterable(data, name="data"):
    """Raise TypeError if data is not iterable; strings and bytes are rejected."""
    if isinstance(data, (str, bytes)):
        raise TypeError(f"{name} must be a list-like iterable, not a string")
    try:
        iter(data)
    except TypeError as exc:
        raise TypeError(f"{name} must be iterable") from exc
    return data


def _transform(data, fn):
    """Apply fn to every leaf value of a nested structure.

    Lists and tuples are rebuilt with the same kind; dicts keep their keys and
    have their values processed; any other value is passed to fn.
    """
    if isinstance(data, list):
        return [_transform(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, fn) for key, value in data.items()}
    return fn(data)


def _safe_equals(value, target):
    """Equality check that never raises."""
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy."""
    _ensure_iterable(data)
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number n to its argument."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder argument must be a real number")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data):
    """Return the distinct elements of data, keeping the first occurrence
    of each and preserving the original order (order-preserving deduplication).

    Hashable elements are compared via hash/equality; unhashable elements
    are compared via equality.
    """
    _ensure_iterable(data)
    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_safe_equals(other, item) for other in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a tuple, a dict (only values are processed, keys are kept)
    or a single value. The returned object has the same kind as the input.
    Containers are traversed rather than replaced, so a container target never matches.
    """

    def fn(value):
        return replacement if _safe_equals(value, target) else value

    return _transform(data, fn)


def batch_map_replace(data, mapping):
    """Replace elements in bulk according to mapping (a dict of old -> new).

    Replacement is simultaneous: each element is looked up once in mapping and
    the replacement value is not itself re-mapped. Nested lists, tuples and dict
    values are processed recursively; dict keys are kept unchanged.
    The returned object has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def fn(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a mapping key.
            pass
        return value

    return _transform(data, fn)
