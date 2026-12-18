"""Core implementations of the data processing module."""

import numbers


def _is_number(value):
    """Return True for real numbers, excluding bool."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _values_match(value, target):
    """Equality check that does not treat booleans as integers (True != 1)."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of data for which condition(item) is truthy.

    The input is not modified.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n."""
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return unique elements of data, preserving first-occurrence order.

    Supports unhashable elements (e.g. lists) through equality comparison.
    """
    result = []
    seen = set()
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable element: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _replace_recursive(data, target, replacement):
    if _values_match(data, target):
        return replacement
    if isinstance(data, list):
        return [_replace_recursive(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(_replace_recursive(item, target, replacement) for item in data)
    if isinstance(data, dict):
        # Only values are processed; keys are kept unchanged.
        return {key: _replace_recursive(value, target, replacement)
                for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to target with replacement.

    data may be a list, a dict (values are processed), a tuple, or a single value.
    The returned object has the same kind as the input. The input is not modified.
    """
    return _replace_recursive(data, target, replacement)


def _lookup(value, table):
    """Return (True, mapped_value) if value is a key in table, else (False, None)."""
    try:
        if value in table:
            return True, table[value]
    except TypeError:
        # Unhashable values cannot be keys of the mapping.
        pass
    return False, None


def _batch_replace(data, table):
    found, mapped = _lookup(data, table)
    if found:
        return mapped
    if isinstance(data, list):
        return [_batch_replace(item, table) for item in data]
    if isinstance(data, tuple):
        return tuple(_batch_replace(item, table) for item in data)
    if isinstance(data, dict):
        return {key: _batch_replace(value, table) for key, value in data.items()}
    return data


def batch_map_replace(data, mapping):
    """Replace many elements at once using mapping {old_value: new_value}.

    mapping may also be an iterable of (old, new) pairs.
    Replacement is single-pass: mapped values are not mapped again.
    data may be a list, a dict (values are processed), a tuple, or a single value.
    The returned object has the same kind as the input. The input is not modified.
    """
    if isinstance(mapping, dict):
        table = mapping
    else:
        try:
            table = dict(mapping)
        except (TypeError, ValueError) as exc:
            raise TypeError("mapping must be a dict or an iterable of pairs") from exc
    return _batch_replace(data, table)
