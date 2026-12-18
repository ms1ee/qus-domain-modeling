"""Recursive replacement and batch mapping utilities."""


def _is_equal(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` with ``replacement`` inside nested data.

    - list  -> returns a new list with elements processed recursively
    - tuple -> returns a new tuple with elements processed recursively
    - dict  -> returns a new dict whose values are processed (keys are kept)
    - other -> returns ``replacement`` if equal to ``target``, else the value itself
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if _is_equal(data, target):
        return replacement
    return data


def _lookup(value, mapping):
    """Return (found, new_value) for a hashable value present in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(val, mapping) for key, val in value.items()}
    found, new_value = _lookup(value, mapping)
    return new_value if found else value


def batch_map_replace(data, mapping):
    """Apply a batch mapping ``{old: new, ...}`` to ``data``.

    - list  -> returns a new list with each element mapped
    - dict  -> returns a new dict whose values are mapped (keys are kept)
    - other -> returns the mapped value, or the value itself if not in mapping

    Nested lists/tuples/dicts are traversed. Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"batch_map_replace: 'mapping' must be a dict, got {type(mapping).__name__}")
    return _map_value(data, mapping)
