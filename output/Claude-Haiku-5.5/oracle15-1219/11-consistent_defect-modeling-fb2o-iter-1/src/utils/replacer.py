"""Recursive Replacer and Batch Mapper & Replacer.

Both functions accept a list, a dict (only its values are processed), or a
single value, and return the same kind of structure they received.
"""


def _is_equal(value, target):
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target``.

    Containers (list, tuple, dict) are traversed recursively. Dict keys are
    left untouched; only values are processed. Leaves equal to ``target``
    are replaced with ``replacement``. The input is not modified.

    Args:
        data: a list, a dict, or a single value.
        target: the value to be replaced.
        replacement: the value to substitute.

    Returns:
        A new structure of the same kind as ``data``.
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
    if _is_equal(data, target):
        return replacement
    return data


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(val, mapping) for key, val in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable leaf cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace many values at once according to ``mapping``.

    Every leaf value found in ``mapping`` is replaced by its mapped value.
    Lists, tuples and dict values are traversed recursively; dict keys are
    left untouched. The input is not modified.

    Args:
        data: a list, a dict, or a single value.
        mapping: a dict of ``{old_value: new_value}``.

    Returns:
        A new structure of the same kind as ``data``.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
