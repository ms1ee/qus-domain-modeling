"""Data processing utilities.

Provides numeric comparison, conditional filtering, adder generation,
unique element extraction, recursive replacement and batch mapping.
Only the Python standard library is used.
"""

from collections import Counter


def _is_hashable(value):
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _safe_equal(a, b):
    """Equality check that never raises, even for unusual objects."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _transform(data, leaf_fn):
    """Recursively apply leaf_fn to every non-container value of data.

    - list   -> new list with each item transformed
    - tuple  -> new tuple with each item transformed
    - dict   -> new dict with keys kept and values transformed
    - other  -> leaf_fn(value)

    The container kind of the input is preserved in the output.
    """
    if isinstance(data, list):
        return [_transform(item, leaf_fn) for item in data]
    if isinstance(data, tuple):
        return tuple(_transform(item, leaf_fn) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, leaf_fn) for key, value in data.items()}
    return leaf_fn(data)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    for value in (a, b):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"compare_numbers expects numbers, got {type(value).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is True.

    Raises TypeError if data is not iterable or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, not None")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Example: add5 = create_adder(5); add5(10) == 15
    Raises TypeError if n is not a number.
    """
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise TypeError("create_adder expects a numeric argument")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return the elements that occur exactly once in data, in original order.

    Occurrence is determined by equality (==), so behavior is identical for
    hashable and unhashable elements. A hash-based count is used as a fast
    path only when every element is hashable and hash-equal values are
    also equal, which is guaranteed for the built-in hashable types used
    as data items. Otherwise an equality-based scan is used.

    Raises TypeError if data is None or not iterable.
    """
    if data is None:
        raise TypeError("extract_unique expects an iterable, not None")
    try:
        items = list(data)
    except TypeError:
        raise TypeError("extract_unique expects an iterable") from None

    if all(_is_hashable(item) for item in items):
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]

    result = []
    for index, item in enumerate(items):
        occurrences = 0
        for other_index, other in enumerate(items):
            if other_index != index and _safe_equal(item, other):
                occurrences += 1
                break
        if occurrences == 0:
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - list  -> returns a list with replacements applied to nested items
    - dict  -> returns a dict; values are processed recursively, keys are kept
    - tuple -> returns a tuple with replacements applied
    - other -> returns replacement if equal to target, otherwise the value itself

    The input is not mutated.
    """
    def leaf(value):
        return replacement if _safe_equal(value, target) else value

    return _transform(data, leaf)


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping in a single pass.

    mapping is a dict of {old_value: new_value}. Each element is looked up
    once, so replacement values are never replaced again (no chaining).
    Structure handling is the same as recursive_replace.
    Raises TypeError if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value):
        if _is_hashable(value):
            if value in mapping:
                return mapping[value]
            return value
        for old, new in mapping.items():
            if _safe_equal(value, old):
                return new
        return value

    return _transform(data, leaf)
