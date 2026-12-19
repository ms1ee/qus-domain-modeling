"""Recursive replacer."""

import copy
from typing import Any

from src.utils._common import values_equal


def recursive_replace(data, target, replacement):
    """Replace every element equal to ``target`` inside nested structures.

    - list  -> returns a new list with each element processed
    - tuple -> returns a new tuple with each element processed
    - dict  -> returns a new dict whose values are processed (keys unchanged)
    - other -> returns ``replacement`` if equal to ``target``, otherwise the value

    The input is never modified. Container values are not matched against
    ``target``; only leaf values are replaced.
    """
    return _replace(data, target, replacement)


def _replace(value: Any, target: Any, replacement: Any) -> Any:
    if isinstance(value, list):
        return [_replace(item, target, replacement) for item in value]
    if isinstance(value, tuple):
        return tuple(_replace(item, target, replacement) for item in value)
    if isinstance(value, dict):
        return {key: _replace(item, target, replacement) for key, item in value.items()}
    if values_equal(value, target):
        return copy.deepcopy(replacement)
    return value
