"""Recursive replacement and batch mapping over nested data structures."""


def _equal(a, b):
    """Equality that does not treat booleans as equal to integers."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` inside ``data`` with ``replacement``.

    - ``data`` may be a list, tuple, dict (only values are processed), or a
      single value.
    - Containers are traversed recursively and returned as the same kind.
    - Leaf values equal to ``target`` are replaced by ``replacement``.
    - The input is not mutated.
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
    if _equal(data, target):
        return replacement
    return data


def _map_value(value, mapping):
    """Map a single hashable value through ``mapping``; leave others unchanged."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Apply ``mapping`` to every element of ``data``.

    - ``mapping`` must be a dict of ``{old_value: new_value}``.
    - ``data`` may be a list, tuple, dict (only values are processed), or a
      single value. Containers are traversed recursively and returned as the
      same kind.
    - Values found as keys in ``mapping`` are replaced by their mapped value.
    - The input is not mutated.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return _map_value(data, mapping)
