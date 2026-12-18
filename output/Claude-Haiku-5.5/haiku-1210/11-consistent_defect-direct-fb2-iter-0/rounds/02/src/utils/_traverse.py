"""Internal helper for walking nested data structures."""


def walk(data, fn):
    """Apply ``fn`` to every leaf value of a nested structure.

    Containers (dict, list, tuple) are rebuilt with the same type; dict keys
    are left untouched and only values are processed. Any other value is a
    leaf and is passed to ``fn``, whose return value replaces it.
    """
    if isinstance(data, dict):
        return {key: walk(value, fn) for key, value in data.items()}
    if isinstance(data, list):
        return [walk(item, fn) for item in data]
    if isinstance(data, tuple):
        return tuple(walk(item, fn) for item in data)
    return fn(data)
