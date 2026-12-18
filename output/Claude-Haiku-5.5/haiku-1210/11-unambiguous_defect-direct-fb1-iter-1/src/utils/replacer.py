"""Recursive replacement in nested structures."""

from ._common import strict_equal


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - A list, tuple or dict is processed recursively (dict keys are kept,
      dict values are processed) and the same container kind is returned.
    - Any other value equal to target is replaced by replacement.
    - The input is not modified.
    """
    if strict_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data
