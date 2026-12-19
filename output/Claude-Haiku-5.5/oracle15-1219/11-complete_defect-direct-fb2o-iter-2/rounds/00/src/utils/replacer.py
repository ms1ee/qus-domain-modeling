"""Recursive replacement within nested structures."""

from typing import Any

from ._traverse import transform


def _same(item: Any, target: Any) -> bool:
    """Equality that does not treat values of different types as equal (e.g. 1 and True)."""
    return type(item) is type(target) and item == target


def recursive_replace(data: Any, target: Any, replacement: Any) -> Any:
    """Replace every occurrence of ``target`` within ``data``.

    ``data`` may be a list, tuple, dict (values are processed, keys are not),
    or a single value. The returned object has the same kind as ``data``.
    Matching nodes are replaced as a whole and not descended into.
    """
    return transform(
        data,
        matches=lambda item: _same(item, target),
        replace=lambda _item: replacement,
    )
