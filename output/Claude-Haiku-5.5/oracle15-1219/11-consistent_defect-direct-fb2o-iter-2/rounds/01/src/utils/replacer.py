"""Recursive replacer for nested data structures."""


def recursive_replace(data, target, replacement):
    """Recursively replace occurrences of ``target`` with ``replacement``.

    Behaviour by input type:
        - list:  a new list with every element processed recursively.
        - tuple: a new tuple with every element processed recursively.
        - dict:  a new dict with the same keys and values processed recursively.
        - other: returns ``replacement`` if the value equals ``target``,
                 otherwise the value unchanged.

    The input is not mutated. Replacement values are not re-processed.

    Returns:
        The same kind of structure as ``data``.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if data == target:
        return replacement
    return data
