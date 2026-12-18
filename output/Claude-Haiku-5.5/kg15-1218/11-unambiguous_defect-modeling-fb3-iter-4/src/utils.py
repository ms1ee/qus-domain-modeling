"""Data processing utilities.

All functions use only the Python standard library.
"""

from numbers import Real

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value):
    """True for real numbers; booleans are deliberately rejected."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _ensure_iterable(data, name="data"):
    """Raise TypeError unless data is a non-string iterable collection."""
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError(f"{name} must be an iterable collection (not str or bytes)")


def _equals(a, b):
    """Equality that never raises."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _walk(data, leaf_fn):
    """Apply leaf_fn to every non-container value of data.

    Dicts are processed on their values only (keys are kept unchanged).
    Lists and tuples are processed element-wise. The returned object has
    the same kind as the input.
    """
    if isinstance(data, dict):
        return {key: _walk(value, leaf_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_walk(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_walk(item, leaf_fn) for item in data)
    return leaf_fn(data)


def _lookup(value, mapping):
    """Return the mapped replacement for value, or value itself if unmapped."""
    try:
        if value in mapping:
            return mapping[value]
        return value
    except TypeError:
        # Unhashable value: fall back to a linear equality search.
        for key, new_value in mapping.items():
            if _equals(value, key):
                return new_value
        return value


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input (bool is rejected) and
    ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers (bool is not accepted)")
    if a != a or b != b:
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    _ensure_iterable(data)
    return [item for item in data if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n."""
    if not _is_number(n):
        raise TypeError("create_adder requires a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Return x + {n!r}."
    return adder


def extract_unique(data):
    """Return the unique elements of data, keeping first-occurrence order.

    Works for unhashable elements too (compared by equality).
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
            if any(_equals(item, previous) for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every element equal to target with replacement at any nesting depth.

    data may be a list, a dict (only its values are processed), a tuple,
    or a single value. The returned object has the same kind as the input.
    Containers themselves are traversed, not compared against target.
    """
    return _walk(data, lambda value: replacement if _equals(value, target) else value)


def batch_map_replace(data, mapping):
    """Replace many elements in one pass using mapping (old value -> new value).

    Replacement is single-pass: values produced by the mapping are not mapped again.
    data may be a list, a dict (only its values are processed), a tuple,
    or a single value. The returned object has the same kind as the input.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of {old_value: new_value}")
    return _walk(data, lambda value: _lookup(value, mapping))
