"""Recursive replacement and batch mapping utilities."""

from collections.abc import Mapping


def _equals(value, target):
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - list: returns a new list with each element processed.
    - tuple: returns a new tuple with each element processed.
    - dict: returns a new dict; keys are kept, values are processed.
    - any other value: returns ``replacement`` if equal to ``target``, else the value.
    The input is not modified.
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
    if _equals(data, target):
        return replacement
    return data


def _build_mapping(mapping):
    """Merge one or more element groups into a single lookup table.

    Accepted forms:
      - a Mapping (dict) of old -> new
      - an iterable whose items are Mappings (groups) or (old, new) pairs.
    Later groups override earlier ones.
    """
    if isinstance(mapping, Mapping):
        return dict(mapping)
    table = {}
    for group in mapping:
        if isinstance(group, Mapping):
            table.update(group)
        elif isinstance(group, tuple) and len(group) == 2:
            table[group[0]] = group[1]
        else:
            raise TypeError("mapping groups must be dicts or (old, new) pairs")
    return table


def _lookup(value, table):
    try:
        if value in table:
            return table[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Map elements of ``data`` through ``mapping`` in a single pass.

    ``mapping`` may be a dict or a list of groups (dicts or (old, new) pairs).
    Replacement is not chained: a mapped value is never mapped again.
    - list / tuple: returns the same kind with each element mapped.
    - dict: returns a new dict with values mapped (keys kept).
    - other value: returns its mapped value, or itself if unmapped.
    """
    table = _build_mapping(mapping)
    return _apply(data, table)


def _apply(data, table):
    if isinstance(data, list):
        return [_apply(item, table) for item in data]
    if isinstance(data, tuple):
        return tuple(_apply(item, table) for item in data)
    if isinstance(data, dict):
        return {key: _apply(value, table) for key, value in data.items()}
    return _lookup(data, table)
