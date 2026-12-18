"""Recursive replacement and batch mapping over nested data structures."""

from collections.abc import Mapping


def _is_hashable(value):
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _recursive_replace(node, target, replacement):
    if _is_hashable(node) or node is None:
        try:
            if node == target:
                return replacement
        except Exception:
            pass
    if isinstance(node, list):
        return [_recursive_replace(item, target, replacement) for item in node]
    if isinstance(node, tuple):
        return tuple(_recursive_replace(item, target, replacement) for item in node)
    if isinstance(node, dict):
        return {k: _recursive_replace(v, target, replacement) for k, v in node.items()}
    return node


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    Args:
        data: a list, a dict (its values are processed, keys are kept),
              or a single value.
        target: the value to be replaced (compared with ==).
        replacement: the value to substitute in.

    Returns:
        A new structure of the same kind as data. Replacement values are
        inserted as-is and are not searched again. Nested lists, tuples and
        dicts are traversed.
    """
    return _recursive_replace(data, target, replacement)


def _normalize_mapping(mapping):
    if isinstance(mapping, Mapping):
        return dict(mapping)
    try:
        return dict(mapping)
    except (TypeError, ValueError) as exc:
        raise TypeError(
            "mapping must be a dict or an iterable of (old, new) pairs"
        ) from exc


def _batch_map(node, mapping):
    if _is_hashable(node) and node in mapping:
        return mapping[node]
    if isinstance(node, list):
        return [_batch_map(item, mapping) for item in node]
    if isinstance(node, tuple):
        return tuple(_batch_map(item, mapping) for item in node)
    if isinstance(node, dict):
        return {k: _batch_map(v, mapping) for k, v in node.items()}
    return node


def batch_map_replace(data, mapping):
    """Replace many elements at once using a mapping of old -> new values.

    Args:
        data: a list, a dict (its values are processed, keys are kept),
              or a single value.
        mapping: a dict {old: new} (or an iterable of (old, new) pairs).

    Returns:
        A new structure of the same kind as data. Each element found in mapping
        is replaced in a single pass; replacement values are not mapped again.

    Raises:
        TypeError: if mapping cannot be interpreted as a mapping.
    """
    mapping = _normalize_mapping(mapping)
    return _batch_map(data, mapping)
