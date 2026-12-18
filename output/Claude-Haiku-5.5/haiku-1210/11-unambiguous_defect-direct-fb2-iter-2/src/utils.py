"""Core data processing utilities.

Provides numeric comparison, conditional filtering, adder generation,
unique extraction, recursive replacement and batch mapping helpers.
"""

import numbers


def _is_real_number(value):
    return isinstance(value, numbers.Real)


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns:
        -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN (not comparable).
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers expects real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("cannot compare NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list with items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Create and return a function that adds n to its argument.

    Raises:
        TypeError: if n is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    return adder


def extract_unique(data):
    """Return unique elements of data, preserving first-occurrence order.

    Works with unhashable elements as well (e.g. lists or dicts).

    Raises:
        TypeError: if data is not iterable.
    """
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc

    result = []
    seen = set()
    for item in iterator:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            # Unhashable item: fall back to equality comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _same_value(value, target):
    return type(value) is type(target) and value == target


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    - A list or tuple is processed element by element and returns the same kind.
    - A dict is returned with the same keys; its values are processed.
    - A single value is replaced if it matches target, otherwise returned as is.

    Matching requires equal value and equal type, so that e.g. True is not
    confused with 1 unless they are of the same type.
    """
    if _same_value(data, target):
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


def batch_map_replace(data, mapping):
    """Replace elements of data according to mapping in a single pass.

    - mapping must be a dict whose keys are the values to replace and whose
      values are the replacements. Replacements are not chained.
    - A list or tuple is processed element by element and returns the same kind.
    - A dict is returned with the same keys; its values are processed.
    - A single value is replaced if it is a key of mapping, otherwise returned as is.

    Raises:
        TypeError: if mapping is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _batch_map_value(data, mapping)


def _batch_map_value(value, mapping):
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value cannot be a mapping key.
        pass

    if isinstance(value, list):
        return [_batch_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_batch_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {
            key: _batch_map_value(item, mapping) for key, item in value.items()
        }
    return value
