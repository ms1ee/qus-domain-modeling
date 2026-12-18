"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch mapping.
"""

from numbers import Real


def _is_real_number(value):
    """Return True for real numeric values (bool is excluded as it is not meaningful here)."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires two real numbers, "
                        f"got {type(a).__name__} and {type(b).__name__}")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing only the items of ``data`` for which
    ``condition(item)`` is truthy. The order of items is preserved.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the input value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from ``data`` keeping first-occurrence order.

    Hashable items are tracked with a set for speed; unhashable items are
    compared by equality so the function works for any input.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _replace_recursive(data, target, replacement):
    """Helper for recursive_replace that walks nested lists, tuples and dicts."""
    if isinstance(data, list):
        return [_replace_recursive(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_recursive(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: _replace_recursive(value, target, replacement)
                for key, value in data.items()}
    if _equals(data, target):
        return replacement
    return data


def _equals(a, b):
    """Equality check that avoids bool/int confusion (e.g. True vs 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    ``data`` may be:
      - a list: every element is processed, a new list of the same kind is returned;
      - a tuple: same as list, a tuple is returned;
      - a dict: its values are processed (keys are kept), a new dict is returned;
      - a single value: returns ``replacement`` if it equals ``target``, otherwise the value.

    Nested structures are processed recursively. The input is not modified.
    """
    return _replace_recursive(data, target, replacement)


def _map_value(value, mapping):
    """Map a single (possibly unhashable) value using ``mapping``."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: search by equality among the mapping keys.
        for key, new_value in mapping.items():
            if _equals(value, key):
                return new_value
    return value


def _batch_map_recursive(data, mapping):
    """Helper for batch_map_replace that walks nested lists, tuples and dicts."""
    if isinstance(data, list):
        return [_batch_map_recursive(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_map_recursive(item, mapping) for item in data)
    if isinstance(data, dict):
        return {key: _batch_map_recursive(value, mapping)
                for key, value in data.items()}
    return _map_value(data, mapping)


def batch_map_replace(data, mapping):
    """Replace many elements at once according to ``mapping`` (old value -> new value).

    ``data`` may be a list, a tuple, a dict (values are processed) or a single value.
    The same kind of structure is returned. Elements not present in ``mapping``
    are left unchanged. Replacement is applied once per element (no chaining).

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map_recursive(data, mapping)
