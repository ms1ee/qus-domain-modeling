"""Recursive replacement and batch mapping over nested data structures."""


def _safe_equal(a, b):
    """Equality that never raises (e.g. for array-like objects)."""
    try:
        return bool(a == b)
    except Exception:
        return False


def _transform(data, match, make_replacement):
    """Walk a nested structure and replace matching nodes.

    A node matching `match` is replaced by make_replacement(node) and not descended into.
    Lists, tuples and dict values are processed recursively and the same kind is returned.
    Dict keys are left unchanged.
    """
    if match(data):
        return make_replacement(data)
    if isinstance(data, list):
        return [_transform(item, match, make_replacement) for item in data]
    if type(data) is tuple:
        return tuple(_transform(item, match, make_replacement) for item in data)
    if isinstance(data, dict):
        return {key: _transform(value, match, make_replacement) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    Args:
        data: a list, a dict (its values are processed), or a single value.
        target: the value to search for.
        replacement: the value to substitute in.

    Returns:
        A new structure of the same kind as data with replacements applied.
        The input is not modified.
    """
    return _transform(
        data,
        lambda node: _safe_equal(node, target),
        lambda node: replacement,
    )


def batch_map_replace(data, mapping):
    """Replace every element found as a key in mapping with its mapped value.

    Args:
        data: a list, a dict (its values are processed), or a single value.
        mapping: a dict of {old_value: new_value}.

    Returns:
        A new structure of the same kind as data with mapped replacements applied.
        The input is not modified.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def match(node):
        try:
            return node in mapping
        except TypeError:
            return False

    return _transform(data, match, lambda node: mapping[node])
