"""Core data processing utilities.

Functions:
    compare_numbers(a, b)
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

from numbers import Real


def _check_number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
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
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Raises TypeError if n is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return the first-occurrence unique elements of data, preserving order.

    Works for hashable and unhashable elements alike.
    Raises TypeError if data is not iterable.
    """
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be an iterable collection")

    result = []
    seen_hashable = set()
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if not any(item == existing for existing in result):
                result.append(item)
    return result


def _is_hashable(value):
    try:
        hash(value)
        return True
    except TypeError:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - A list or tuple is processed element by element (returns same kind).
    - A dict has its values processed; keys are left untouched (returns dict).
    - Any other value is replaced if it equals target, otherwise returned as is.
    The replacement itself is inserted as-is and is not processed further.
    """

    def _walk(value):
        if _is_equal(value, target):
            return replacement
        if isinstance(value, list):
            return [_walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_walk(item) for item in value)
        if isinstance(value, dict):
            return {key: _walk(val) for key, val in value.items()}
        return value

    return _walk(data)


def _is_equal(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping of old -> new values.

    All replacements happen in a single pass, so replaced values are never
    replaced again. Nested lists, tuples and dict values are processed; dict
    keys are left untouched. Returns the same kind of structure as data.

    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def _walk(value):
        if _is_hashable(value) and value in mapping:
            return mapping[value]
        if isinstance(value, list):
            return [_walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(_walk(item) for item in value)
        if isinstance(value, dict):
            return {key: _walk(val) for key, val in value.items()}
        return value

    return _walk(data)
