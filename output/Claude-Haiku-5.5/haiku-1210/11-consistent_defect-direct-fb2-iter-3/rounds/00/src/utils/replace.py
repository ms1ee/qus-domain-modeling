"""Recursive replacement and batch mapping utilities."""

from collections.abc import Mapping


def _equals(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list: each element is processed; a new list is returned.
    - tuple: each element is processed; a new tuple is returned.
    - dict: values are processed (keys are left unchanged); a new dict is returned.
    - any other value: returned as ``replacement`` if it equals ``target``,
      otherwise returned unchanged.

    The replacement itself is not further processed, and the input is not modified.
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
    if _equals(data, target):
        return replacement
    return data


def _lookup(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace elements found in ``mapping`` with their mapped values in one pass.

    ``mapping`` is a dict of ``old_value -> new_value``. Mapped values are not
    re-mapped, so chained replacements do not occur.

    - list: each element is mapped; a new list is returned.
    - tuple: each element is mapped; a new tuple is returned.
    - dict: values are mapped (keys are left unchanged); a new dict is returned.
    - any other value: mapped if present in ``mapping``, otherwise unchanged.

    Raises TypeError if ``mapping`` is not a Mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict-like object")
    return _batch_map(data, mapping)


def _batch_map(data, mapping):
    if isinstance(data, dict):
        return {key: _batch_map(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [_batch_map(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map(item, mapping) for item in data)
    return _lookup(data, mapping)
