"""Batch mapping and replacement."""

from typing import Any, Mapping

from ._traverse import transform


def _is_key(item: Any, mapping: Mapping) -> bool:
    try:
        return item in mapping
    except TypeError:
        # Unhashable items cannot be keys of the mapping.
        return False


def batch_map_replace(data: Any, mapping: Mapping) -> Any:
    """Replace each element of ``data`` found in ``mapping`` with its mapped value.

    ``data`` may be a list, tuple, dict (values are processed, keys are not),
    or a single value. The returned object has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a dict-like mapping.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError(f"mapping must be a mapping, got {type(mapping).__name__}")
    return transform(
        data,
        matches=lambda item: _is_key(item, mapping),
        replace=lambda item: mapping[item],
    )
