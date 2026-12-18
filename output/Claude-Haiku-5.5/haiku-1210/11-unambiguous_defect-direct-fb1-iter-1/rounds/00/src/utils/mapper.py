"""Batch mapping and replacement."""

from ._common import lookup_mapping


def _map_value(value, mapping):
    found, new_value = lookup_mapping(value, mapping)
    return new_value if found else value


def batch_map_replace(data, mapping):
    """Replace elements according to mapping (old -> new).

    - list/tuple: each element is mapped.
    - dict: each value is mapped; keys are kept.
    - any other value: mapped directly.
    Nested containers are not recursed into; the same container kind is returned.
    The mapping may be a dict or an iterable of (old, new) pairs.
    Raises TypeError if mapping cannot be interpreted as a dict.
    """
    if not isinstance(mapping, dict):
        try:
            mapping = dict(mapping)
        except (TypeError, ValueError):
            raise TypeError("mapping must be a dict or an iterable of pairs") from None

    if isinstance(data, list):
        return [_map_value(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_map_value(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _map_value(value, mapping) for key, value in data.items()}
    return _map_value(data, mapping)
