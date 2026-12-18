"""Data processing utilities.

Provides the functional operations of the Data Processing Module:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from numbers import Real


def _is_real_number(value):
    """Return True for int/float-like values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _safe_equal(left, right):
    """Equality check that never raises (returns False on failure)."""
    try:
        return bool(left == right)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a list containing only the items of ``data`` for which
    ``condition(item)`` returns a truthy value.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("create_adder expects a real number, "
                        f"got {type(n).__name__}")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def _freeze(value):
    """Return a hashable key that compares equal exactly when ``value`` does.

    Lists, tuples, dicts and sets are converted recursively. Returns None if
    the value cannot be converted (e.g. unhashable custom objects).
    """
    if isinstance(value, list):
        parts = [_freeze(item) for item in value]
        if any(part is None for part in parts):
            return None
        return ("list", tuple(parts))
    if isinstance(value, tuple):
        parts = [_freeze(item) for item in value]
        if any(part is None for part in parts):
            return None
        return ("tuple", tuple(parts))
    if isinstance(value, dict):
        pairs = []
        for key, item in value.items():
            frozen_item = _freeze(item)
            if frozen_item is None:
                return None
            pairs.append((key, frozen_item))
        try:
            return ("dict", frozenset(pairs))
        except TypeError:
            return None
    if isinstance(value, (set, frozenset)):
        try:
            return ("set", frozenset(value))
        except TypeError:
            return None
    try:
        hash(value)
    except TypeError:
        return None
    return ("value", value)


def extract_unique(data):
    """Return the distinct elements of ``data`` in first-occurrence order.

    Duplicates are removed while the original order of the first occurrences
    is preserved, e.g. ``[3, 1, 3, 2, 1]`` -> ``[3, 1, 2]``. Elements are
    compared with Python equality (``==``). Hashable elements and common
    containers (list, tuple, dict, set) are handled in linear time; any other
    unhashable element is compared pairwise.
    """
    items = list(data)
    result = []
    seen_keys = set()
    seen_raw = []
    for item in items:
        key = _freeze(item)
        if key is not None:
            if key in seen_keys:
                continue
            seen_keys.add(key)
            result.append(item)
        else:
            if any(_safe_equal(item, previous) for previous in seen_raw):
                continue
            seen_raw.append(item)
            result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - If ``data`` is a list, a new list is returned with each element processed.
    - If ``data`` is a dict, a new dict is returned whose values are processed
      (keys are kept unchanged).
    - If ``data`` is a tuple, a new tuple is returned with each element processed.
    - Otherwise ``data`` is a single value: ``replacement`` is returned if it
      equals ``target``, else ``data`` itself.

    The replacement value is inserted as-is and is not recursed into.
    """
    if _safe_equal(data, target):
        return replacement
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement)
                for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    return data


def _map_value(value, mapping):
    """Apply ``mapping`` to a value, recursing into containers.

    Each element is looked up once, so mappings are applied simultaneously
    and replacement values are never mapped again.
    """
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable values cannot be keys in the mapping.
        pass
    return value


def batch_map_replace(data, mapping):
    """Map elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict of ``{old_value: new_value}`` pairs. Every element
    of ``data`` that is a key of ``mapping`` is replaced by the corresponding
    value.

    - If ``data`` is a list, a new list is returned.
    - If ``data`` is a dict, a new dict is returned whose values are mapped
      (keys are kept unchanged).
    - If ``data`` is a tuple, a new tuple is returned.
    - Otherwise ``data`` is a single value and the mapped value (or the value
      itself when it is not in ``mapping``) is returned.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
