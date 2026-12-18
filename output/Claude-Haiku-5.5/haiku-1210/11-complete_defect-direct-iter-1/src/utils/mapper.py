"""Batch Mapper & Replacer."""


def _map_value(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        return value
    return value


def _map(value, mapping):
    if isinstance(value, dict):
        return {k: _map(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_map(v, mapping) for v in value]
    if isinstance(value, tuple):
        return tuple(_map(v, mapping) for v in value)
    return _map_value(value, mapping)


def batch_map_replace(data, mapping):
    """Replace many elements at once using ``mapping`` (old -> new).

    ``data`` may be a list, a dict (only values are processed), a tuple,
    or a single value; the returned object has the same kind as ``data``.
    Replacement is applied in a single pass, so new values are never
    re-mapped. Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map(data, mapping)
