"""Data processing utilities.

Top-level module of the Localized Data Processing Platform. Every function is
pure (no global state) and validates its inputs, raising TypeError or
ValueError for invalid arguments.
"""

import math
import numbers
from collections.abc import Iterable, Mapping


def _ensure_real(value, label):
    """Raise TypeError unless value is a real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{label} must be a real number, got {type(value).__name__}"
        )
    return value


def _ensure_iterable_data(data, label="data"):
    """Raise TypeError unless data is a non-string, non-mapping iterable."""
    if isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise TypeError(
            f"{label} must be a list, tuple or other non-string iterable, "
            f"got {type(data).__name__}"
        )
    return data


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if (isinstance(a, float) and math.isnan(a)) or (
        isinstance(b, float) and math.isnan(b)
    ):
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which condition(item) is truthy.

    The original order is preserved. Raises TypeError if condition is not
    callable or data is not an iterable collection.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    _ensure_iterable_data(data)
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n is not a real number.
    """
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each distinct element.

    The original order is preserved. Hashable items are de-duplicated with a
    set; unhashable items (e.g. lists, dicts) are de-duplicated by equality.
    Raises TypeError if data is not an iterable collection.
    """
    _ensure_iterable_data(data)
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if item in result:
                continue
        result.append(item)
    return result


def _matches(value, target):
    """Return True if value equals target, treating bool and non-bool as distinct."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic __eq__
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - A list or tuple is processed element by element and returned as the same kind.
    - A dict is processed value by value (keys are kept) and returned as a dict.
    - Any other value is returned as replacement if it equals target, else unchanged.

    The input object is not modified; a new structure is returned.
    """
    if _matches(data, target):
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


def _lookup(value, mapping):
    """Return (found, new_value) for value in mapping; unhashable values are not found."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, None


def _map_value(value, mapping):
    found, new_value = _lookup(value, mapping)
    if found:
        return new_value
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of old -> new values.

    - data may be a list, a dict (values are processed, keys kept) or a single value.
    - Nested lists, tuples and dicts are processed recursively.
    - Replacement is single-pass: a replaced value is never mapped again.
    - Returns the same kind of structure as data.

    Raises TypeError if mapping is not a mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(
            f"mapping must be a dict-like object, got {type(mapping).__name__}"
        )
    return _map_value(data, mapping)
