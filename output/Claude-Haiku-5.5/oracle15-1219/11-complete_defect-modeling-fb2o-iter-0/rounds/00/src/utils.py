"""Data processing utilities.

Provides the core data processing functions of the platform:
numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch
mapping/replacement.
"""

from collections.abc import Mapping
from numbers import Real


def _check_number(value, name):
    """Raise TypeError if value is not a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def _iterate(data, name="data"):
    """Return an iterator over data or raise TypeError if not iterable."""
    try:
        return iter(data)
    except TypeError as exc:
        raise TypeError(
            f"{name} must be iterable, got {type(data).__name__}"
        ) from exc


def _values_equal(a, b):
    """Equality check that does not treat bool and int/float as equal."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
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


def filter_data(data, condition):
    """Return a new list with the items of data for which condition(item) is truthy.

    Raises TypeError if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    return [item for item in _iterate(data) if condition(item)]


def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number.
    """
    _check_number(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique items from data, keeping first-occurrence order.

    Works with unhashable items as well (compared by equality).
    """
    result = []
    seen = set()
    unhashable_seen = []
    for item in _iterate(data):
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if item in unhashable_seen:
                continue
            unhashable_seen.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Replace every element equal to target with replacement, recursively.

    data may be a list, a tuple, a dict (its values are processed, keys are
    kept as they are) or a single value. The same kind of object is returned.
    """
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return replacement if _values_equal(data, target) else data


def _map_single(value, mapping):
    """Map a single leaf value through mapping, leaving it unchanged if absent."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements of data using a mapping of old -> new values.

    data may be a list, a tuple, a dict (its values are processed, keys are
    kept as they are) or a single value. The same kind of object is returned.
    Replacement is done in a single pass, so replacement values are not
    re-mapped. Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(
            f"mapping must be a Mapping, got {type(mapping).__name__}"
        )
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return _map_single(data, mapping)
