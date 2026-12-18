"""Recursive replacement and batch mapping over nested data structures."""


def _transform(value, leaf_fn, active):
    """Rebuild value, applying leaf_fn to every non-container leaf.

    Lists, tuples and dicts (values only) are rebuilt with the same kind.
    ``active`` holds ids of containers on the current recursion path so
    that circular references raise ValueError instead of recursing forever.
    """
    if isinstance(value, (list, tuple, dict)):
        key = id(value)
        if key in active:
            raise ValueError("circular reference detected in data")
        active.add(key)
        try:
            if isinstance(value, list):
                return [_transform(item, leaf_fn, active) for item in value]
            if isinstance(value, tuple):
                return tuple(_transform(item, leaf_fn, active) for item in value)
            return {k: _transform(v, leaf_fn, active) for k, v in value.items()}
        finally:
            active.discard(key)
    return leaf_fn(value)


def _equals(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (values are processed, keys are kept),
    a tuple, or a single value. The same kind of structure is returned.
    """
    def leaf(value):
        return replacement if _equals(value, target) else value

    return _transform(data, leaf, set())


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    mapping is a dict {old_value: new_value}. Each matching element is
    replaced by its mapped value; replaced values are not re-mapped.
    Unhashable elements are left unchanged. data may be a list, a dict
    (values are processed, keys are kept), a tuple, or a single value.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def leaf(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            pass
        return value

    return _transform(data, leaf, set())
