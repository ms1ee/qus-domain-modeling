"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
unique extraction, recursive replacement, and batch mapping/replacement.
"""

from numbers import Real


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _matches(value, target):
    """Equality check that does not treat booleans and integers as equal."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number (booleans rejected).
    """
    if not _is_number(a):
        raise TypeError(f"a must be a real number, got {type(a).__name__}")
    if not _is_number(b):
        raise TypeError(f"b must be a real number, got {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection of items")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection of items") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_number(n):
        raise TypeError(f"n must be a real number, got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements preserving first-occurrence order.

    Hashable items are tracked with a set; unhashable items fall back to
    equality comparison.

    Raises:
        TypeError: if data is not iterable.
    """
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection of items")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection of items") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable item: compare by equality against existing results.
            if any(_matches(item, existing) for existing in result):
                continue
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace occurrences of target with replacement.

    - A list or tuple is processed element by element and returned as the same kind.
    - A dict is returned with the same keys; its values are processed.
    - Any other value is replaced by replacement if it matches target.

    Replacement values are not recursed into.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _matches(data, target):
        return replacement
    return data


def _lookup_mapping(value, mapping):
    """Return (True, new_value) if value is a key in mapping, else (False, None)."""
    try:
        if value in mapping:
            return True, mapping[value]
        return False, None
    except TypeError:
        # Unhashable value: fall back to equality comparison.
        for old, new in mapping.items():
            if _matches(value, old):
                return True, new
        return False, None


def batch_map_replace(data, mapping):
    """Replace elements in data according to mapping in a single pass.

    mapping is a dict {old_value: new_value}. Each element is looked up once,
    so replacement values are never chained into further replacements.

    - A list or tuple is processed element by element and returned as the same kind.
    - A dict is returned with the same keys; its values are processed.
    - Any other value is replaced if it is a key in mapping, otherwise returned unchanged.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    found, new_value = _lookup_mapping(data, mapping)
    if found:
        return new_value
    return data
