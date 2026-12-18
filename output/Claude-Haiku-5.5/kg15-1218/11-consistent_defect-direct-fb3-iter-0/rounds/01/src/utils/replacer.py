"""Recursive replacer and batch mapper for nested data structures."""


def _equal(value, target):
    try:
        return bool(value == target)
    except Exception:
        return False


def _process_child(value, find):
    """Process a nested value: replace if matched, otherwise recurse into containers."""
    found, new_value = find(value)
    if found:
        return new_value
    if isinstance(value, dict):
        return {k: _process_child(v, find) for k, v in value.items()}
    if isinstance(value, list):
        return [_process_child(v, find) for v in value]
    if isinstance(value, tuple):
        return tuple(_process_child(v, find) for v in value)
    return value


def _process_root(data, find):
    """Process the top-level input while preserving its kind.

    The top-level container itself is never replaced; only its contents are.
    Dict keys are left untouched; only values are processed.
    """
    if isinstance(data, dict):
        return {k: _process_child(v, find) for k, v in data.items()}
    if isinstance(data, list):
        return [_process_child(v, find) for v in data]
    if isinstance(data, tuple):
        return tuple(_process_child(v, find) for v in data)
    return _process_child(data, find)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed), a tuple,
    or a single value. Nested lists, tuples and dicts are traversed.
    The return value has the same kind as ``data``. The input is not modified.
    """
    def find(value):
        if _equal(value, target):
            return True, replacement
        return False, None

    return _process_root(data, find)


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` (a dict of old -> new) in one pass.

    All replacements are applied simultaneously, so a replaced value is never
    replaced again. ``data`` may be a list, a dict (only its values are
    processed), a tuple, or a single value; nested structures are traversed.
    The return value has the same kind as ``data``. The input is not modified.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict of old -> new values")

    def find(value):
        try:
            if value in mapping:
                return True, mapping[value]
        except TypeError:
            # Unhashable value: fall through to equality-based lookup.
            pass
        for old, new in mapping.items():
            if _equal(value, old):
                return True, new
        return False, None

    return _process_root(data, find)
