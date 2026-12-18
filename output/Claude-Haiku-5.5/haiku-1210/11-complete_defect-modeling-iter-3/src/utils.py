"""Data processing module.

Provides the core data processing functions:

* compare_numbers      - universal numeric comparison
* filter_data          - conditional filtering with custom predicates
* create_adder         - dynamically generated addition functions
* extract_unique       - order-preserving de-duplication
* recursive_replace    - replacement inside nested structures
* batch_map_replace    - batch mapping over multiple element groups
"""

from collections.abc import Mapping


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_number(value):
    """Return True for int/float values, excluding bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _equals(value, target):
    """Type-aware equality: avoids treating True as 1 or False as 0."""
    if isinstance(value, bool) != isinstance(target, bool):
        return False
    try:
        return bool(value == target)
    except Exception:  # pragma: no cover - defensive for exotic objects
        return False


# ---------------------------------------------------------------------------
# Numeric comparator
# ---------------------------------------------------------------------------

def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires two numeric (int or float) arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("compare_numbers does not support NaN values")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


# ---------------------------------------------------------------------------
# Conditional filter
# ---------------------------------------------------------------------------

def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Raises:
        TypeError: if condition is not callable or data is not a non-string iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if isinstance(data, (str, bytes)) or not hasattr(data, "__iter__"):
        raise TypeError("data must be a non-string iterable")
    return [item for item in data if condition(item)]


# ---------------------------------------------------------------------------
# Dynamic adder generator
# ---------------------------------------------------------------------------

def create_adder(n):
    """Return a function add(x) that returns x + n.

    Raises:
        TypeError: if n is not an int or float (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("create_adder requires a numeric (int or float) addend")

    def adder(x):
        return x + n

    adder.__name__ = "add_{}".format(n)
    adder.addend = n
    return adder


# ---------------------------------------------------------------------------
# Unique list extractor
# ---------------------------------------------------------------------------

def extract_unique(data):
    """Return a list of the first occurrence of each distinct element, keeping order.

    Hashable items are tracked with a set; unhashable items (e.g. dicts, lists)
    are tracked by equality so they can be de-duplicated as well.

    Raises:
        TypeError: if data is not an iterable.
    """
    if not hasattr(data, "__iter__"):
        raise TypeError("extract_unique requires an iterable")

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in data:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if item in seen_unhashable:
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


# ---------------------------------------------------------------------------
# Recursive replacer
# ---------------------------------------------------------------------------

def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of target with replacement.

    * data is a list  -> returns a new list with each element processed.
    * data is a tuple -> returns a new tuple with each element processed.
    * data is a dict  -> returns a new dict; keys are kept, values are processed.
    * otherwise       -> returns replacement if data equals target, else data.

    Any node equal to target is replaced as a whole (so a container equal to
    target is replaced without descending into it). The input is not mutated.
    """
    if _equals(data, target):
        return replacement
    if isinstance(data, dict):
        return {k: recursive_replace(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [recursive_replace(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(v, target, replacement) for v in data)
    return data


# ---------------------------------------------------------------------------
# Batch mapper & replacer
# ---------------------------------------------------------------------------

def _normalize_groups(mapping):
    """Convert mapping into an ordered list of group dictionaries.

    * If every value of ``mapping`` is itself a mapping, each value is a group
      (Map<String, Map<Object, Object>> form) and groups are applied in order.
    * Otherwise ``mapping`` itself is treated as a single group.
    """
    if not isinstance(mapping, Mapping):
        raise TypeError("mapping must be a dict (a mapping of groups or a single mapping)")
    if not mapping:
        return []
    if all(isinstance(group, Mapping) for group in mapping.values()):
        return list(mapping.values())
    return [mapping]


def _map_leaf(value, groups):
    """Apply each group in turn to a scalar value; unhashable values are returned as-is."""
    for group in groups:
        try:
            if value in group:
                value = group[value]
        except TypeError:
            return value
    return value


def _apply_batch(data, groups):
    if isinstance(data, dict):
        return {k: _apply_batch(v, groups) for k, v in data.items()}
    if isinstance(data, list):
        return [_apply_batch(v, groups) for v in data]
    if isinstance(data, tuple):
        return tuple(_apply_batch(v, groups) for v in data)
    return _map_leaf(data, groups)


def batch_map_replace(data, mapping):
    """Map and replace elements of data using one or more element groups.

    ``mapping`` may be:
      * a dict of groups: {"group_name": {old: new, ...}, ...}
      * a single flat dict: {old: new, ...}

    Groups are applied in insertion order; within each group, a scalar element
    equal to a key is replaced with the corresponding value. Containers
    (list, tuple, dict) are traversed recursively, dict keys are kept, and the
    same kind of structure is returned. Input is not mutated.

    Raises:
        TypeError: if mapping is not a dict.
    """
    groups = _normalize_groups(mapping)
    if not groups:
        return _apply_batch(data, [])
    return _apply_batch(data, groups)
