"""Recursive replacement and batch mapping utilities for nested data."""

_NOT_FOUND = object()


def _same(a, b):
    """Equality that does not treat booleans and integers as equal (e.g. True != 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def _replace_tree(data, matcher, replacer):
    """Walk ``data`` and replace nodes for which ``matcher`` returns a non-sentinel.

    ``matcher(node)`` returns ``_NOT_FOUND`` when the node should not be replaced,
    otherwise the replacement value. Matched nodes are not descended into.
    Containers (list, tuple, dict) are rebuilt with the same type.
    """
    found = matcher(data)
    if found is not _NOT_FOUND:
        return found
    if isinstance(data, list):
        return [_replace_tree(item, matcher, replacer) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_tree(item, matcher, replacer) for item in data)
    if isinstance(data, dict):
        return {key: _replace_tree(value, matcher, replacer) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only values are processed, keys are kept),
    a tuple, or a single value. The same kind of object is returned.
    """

    def matcher(node):
        return replacement if _same(node, target) else _NOT_FOUND

    return _replace_tree(data, matcher, None)


def batch_map_replace(data, mapping):
    """Replace elements in batch according to ``mapping`` (``{old: new, ...}``).

    Every element (searched recursively through lists, tuples and dict values)
    that equals a key of ``mapping`` is replaced by the corresponding value.
    Replacement values are not re-mapped. Dict keys are never changed.
    ``data`` may be a list, a dict, a tuple or a single value; the same kind
    of object is returned.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def matcher(node):
        for old, new in mapping.items():
            if _same(node, old):
                return new
        return _NOT_FOUND

    return _replace_tree(data, matcher, None)
