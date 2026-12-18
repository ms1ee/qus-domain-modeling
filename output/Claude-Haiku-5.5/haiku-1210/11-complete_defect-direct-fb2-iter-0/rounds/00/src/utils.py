"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
order-preserving unique extraction, recursive replacement and batch
mapping/replacement.
"""

import numbers

__all__ = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


def _is_number(value):
    """Return True for real numbers, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _values_equal(a, b):
    """Equality check that does not treat booleans as numbers (True != 1)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects two real numbers (bool is not accepted)")
    if a != a or b != b:
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items of data for which condition(item) is truthy."""
    if not isinstance(data, (list, tuple)):
        raise TypeError("filter_data expects data to be a list or tuple")
    if not callable(condition):
        raise TypeError("filter_data expects condition to be callable")
    return [item for item in data if condition(item)]


def create_adder(n):
    """Create and return a function add(x) that returns x + n.

    Raises TypeError if n or the argument passed later is not a real number.
    """
    if not _is_number(n):
        raise TypeError("create_adder expects a real number")

    def adder(x):
        if not _is_number(x):
            raise TypeError("adder expects a real number")
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.__doc__ = "Add {} to the input value.".format(n)
    return adder


def extract_unique(data):
    """Return the first occurrence of each distinct element, preserving order.

    Hashable elements are deduplicated with a set; unhashable elements
    (such as lists or dicts) are deduplicated by equality.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError("extract_unique expects data to be a list or tuple")
    unique = []
    seen = set()
    unhashable = []
    for item in data:
        try:
            if item in seen:
                continue
            seen.add(item)
        except TypeError:
            if any(_values_equal(item, previous) for previous in unhashable):
                continue
            unhashable.append(item)
        unique.append(item)
    return unique


def recursive_replace(data, target, replacement):
    """Replace every element equal to target with replacement, recursively.

    data may be a list, a tuple, a dict (its values are processed, keys are
    kept) or a single value. The returned object has the same kind as data.
    A matched value is replaced as a whole and is not descended into.
    """
    if _values_equal(data, target):
        return replacement
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    return data


def _normalize_mapping(mapping):
    """Convert a dict or a list of (old, new) pairs into an ordered list of pairs."""
    if isinstance(mapping, dict):
        return list(mapping.items())
    if isinstance(mapping, (list, tuple)):
        pairs = []
        for entry in mapping:
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                raise ValueError("each mapping entry must be an (old, new) pair")
            pairs.append((entry[0], entry[1]))
        return pairs
    raise TypeError("mapping must be a dict or a list of (old, new) pairs")


def _find_replacement(value, pairs):
    for old, new in pairs:
        if _values_equal(value, old):
            return True, new
    return False, None


def _batch_map(value, pairs):
    found, new = _find_replacement(value, pairs)
    if found:
        return new
    if isinstance(value, list):
        return [_batch_map(item, pairs) for item in value]
    if isinstance(value, tuple):
        return tuple(_batch_map(item, pairs) for item in value)
    if isinstance(value, dict):
        return {key: _batch_map(item, pairs) for key, item in value.items()}
    return value


def batch_map_replace(data, mapping):
    """Apply a batch of old -> new replacements in one pass.

    mapping is a dict {old: new} or a list of (old, new) pairs (earlier pairs
    take precedence). Each element is replaced at most once, so replacement
    values are never mapped again. data may be a list, a tuple, a dict
    (its values are processed, keys are kept) or a single value; the
    returned object has the same kind as data.
    """
    pairs = _normalize_mapping(mapping)
    return _batch_map(data, pairs)
