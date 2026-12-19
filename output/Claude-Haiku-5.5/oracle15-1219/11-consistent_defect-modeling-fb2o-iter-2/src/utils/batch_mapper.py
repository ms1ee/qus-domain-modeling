"""Batch mapper & replacer."""

import copy
from collections.abc import Mapping
from typing import Any

from src.utils._common import values_equal


def batch_map_replace(data, mapping):
    """Replace many elements in one pass using an ``old -> new`` mapping.

    - list  -> returns a new list with each element mapped
    - tuple -> returns a new tuple with each element mapped
    - dict  -> returns a new dict whose values are mapped (keys unchanged)
    - other -> returns the mapped value, or the value itself if unmapped

    Replacements are applied in a single pass, so a replacement value is never
    mapped again (no chained replacement). ``mapping`` must be a dict-like object.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(f"mapping must be a dict, got {type(mapping).__name__}")
    return _map(data, mapping)


def _map(value: Any, mapping: Mapping) -> Any:
    if isinstance(value, list):
        return [_map(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map(item, mapping) for key, item in value.items()}
    return _lookup(value, mapping)


def _lookup(value: Any, mapping: Mapping) -> Any:
    for old, new in mapping.items():
        if values_equal(value, old):
            return copy.deepcopy(new)
    return value
