"""Core data processing utilities.

Provides the functions described in the Interface section:
compare_numbers, filter_data, create_adder, extract_unique,
recursive_replace and batch_map_replace.
"""

from numbers import Real


def _is_real_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _ensure_iterable(data, name="data"):
    """Raise TypeError if data is not iterable, otherwise return an iterator."""
    if data is None:
        raise TypeError(f"{name} must be an iterable, not None")
    try:
        return iter(data)
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable") from exc


def _safe_equal(a, b):
    """Equality check that never propagates exceptions from exotic types."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only items for which condition(item) is truthy."""
    if not callable(condition):
        raise TypeError("condition must be callable")
    iterator = _ensure_iterable(data)
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n."""
    if not _is_real_number(n):
        raise TypeError("n must be a real numeric value")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements keeping first-occurrence order.

    Works with unhashable elements too (compared by equality).
    """
    iterator = _ensure_iterable(data)
    result = []
    seen = set()
    unhashable_seen = []
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(_safe_equal(item, prev) for prev in unhashable_seen):
                continue
            unhashable_seen.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    - A matching value (at any depth) is replaced by replacement.
    - Lists and tuples are rebuilt with the same type.
    - Dicts are rebuilt; keys are left untouched, values are processed.
    - Any other single value is returned unchanged if it does not match.
    The replacement itself is not processed further.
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


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    mapping is a dict of {old_value: new_value}. Each element found in
    mapping is replaced by its mapped value (no chained replacement).
    Lists, tuples and dict values are processed recursively; the return
    type matches the input type.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)


def _map_value(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key; process it as a container.
        pass

    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value
