"""Batch mapper and replacer."""

from collections.abc import Mapping


def _map_single(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements according to a mapping, in a single pass.

    Behaviour by input type:
        - list:  a new list with each element mapped (nested structures
                 are processed recursively).
        - tuple: a new tuple with each element mapped.
        - dict:  a new dict with the same keys and mapped values.
        - other: ``mapping[value]`` if ``value`` is a key, otherwise the value.

    Replacements are applied in one pass, so a replaced value is never mapped
    again. The input is not mutated.

    Args:
        data: a list, dict, tuple, or single value.
        mapping: a mapping from old values to new values.

    Returns:
        The same kind of structure as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a Mapping (e.g. dict)")
    if isinstance(data, list):
        return [batch_map_replace(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(batch_map_replace(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: batch_map_replace(value, mapping) for key, value in data.items()}
    return _map_single(data, mapping)
