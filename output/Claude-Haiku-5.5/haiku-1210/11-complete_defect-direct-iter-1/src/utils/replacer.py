"""Recursive Replacer."""


def _is_bool(value):
    return isinstance(value, bool)


def _values_equal(value, target):
    """Equality that does not treat booleans as equal to integers."""
    if _is_bool(value) != _is_bool(target):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def _replace(value, target, replacement):
    if isinstance(value, dict):
        return {k: _replace(v, target, replacement) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace(v, target, replacement) for v in value)
    if _values_equal(value, target):
        return replacement
    return value


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only values are processed; keys are kept),
    a tuple, or a single value. The returned object has the same kind as
    ``data``. Nested containers are handled recursively.
    """
    return _replace(data, target, replacement)
