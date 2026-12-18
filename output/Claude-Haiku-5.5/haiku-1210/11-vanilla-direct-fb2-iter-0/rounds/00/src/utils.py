"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""


def _is_number(value):
    """Return True for real numbers (int or float), excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _safe_equals(a, b):
    """Compare two values for equality, treating comparison errors as unequal."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two real numbers (int or float)")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items of ``data`` for which
    ``condition(item)`` is truthy, preserving their original order.

    Raises TypeError if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data requires data to be a list or tuple")
    if not callable(condition):
        raise TypeError("filter_data requires condition to be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number. The returned function
    raises TypeError if its argument is not a real number.
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a real number (int or float)")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder requires a real number (int or float)")
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of the first occurrence of each unique element of ``data``,
    preserving the original order.

    Hashable elements are tracked with a set; unhashable elements (such as
    lists or dicts) are tracked by equality.
    Raises TypeError if ``data`` is not a list or tuple.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique requires data to be a list or tuple")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(_safe_equals(item, previous) for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    - If ``data`` is a list, tuple, or dict, the same kind of container is
      returned with its elements processed recursively (dict keys are kept,
      dict values are processed).
    - Otherwise, if ``data`` equals ``target``, ``replacement`` is returned;
      else ``data`` is returned unchanged.
    The original input is not modified.
    """
    if _safe_equals(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    return data


def _map_value(value, mapping):
    """Map a single value (or a nested container) using ``mapping``."""
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, mapping) for key, item in value.items()}
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable scalar-like value cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Replace values according to ``mapping`` (a dict of old -> new).

    - If ``data`` is a list, tuple, or dict, the same kind of container is
      returned with values mapped recursively (dict keys are kept).
    - If ``data`` is a single value, its mapped value is returned when it is
      a key of ``mapping``; otherwise the value is returned unchanged.
    Each element is mapped once; mapped results are not mapped again.
    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("batch_map_replace requires mapping to be a dict")
    return _map_value(data, mapping)
