"""Recursive replacement and batch mapping utilities."""

from collections.abc import Mapping


def _safe_equals(a, b):
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - list: returns a new list with elements processed.
    - tuple: returns a new tuple with elements processed.
    - dict: returns a new dict whose values are processed (keys kept).
    - single value: returns replacement if it equals target, otherwise the value.
    """
    if _safe_equals(data, target):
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
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys in the mapping.
        pass
    return value


def _batch_map(data, mapping):
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    return _lookup(data, mapping)


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping (a dict of old -> new).

    All replacements are applied in a single pass, so replacement values are
    never mapped again. Lists, tuples and dict values are processed recursively;
    a single value is returned mapped (or unchanged if not in mapping).
    Raises TypeError if mapping is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object of old -> new pairs")
    return _batch_map(data, mapping)
