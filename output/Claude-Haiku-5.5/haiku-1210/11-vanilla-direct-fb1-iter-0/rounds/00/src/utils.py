"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement, and batch mapping
and replacement over lists, dicts, and single values.
"""

from numbers import Real


def _is_real(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _equal(a, b):
    """Safely compare two values for equality, returning False on errors."""
    try:
        return bool(a == b)
    except Exception:
        return False


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
    """
    if not _is_real(a) or not _is_real(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition(item)`` is truthy.

    Raises:
        TypeError: if ``data`` is not iterable (or is a string/bytes/dict-like
            non-sequence is not required; any iterable is accepted except str/bytes)
            or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Create and return a function ``adder(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data):
    """Return a list of unique elements from ``data`` in first-occurrence order.

    Hashable elements are deduplicated with a set; unhashable elements are
    deduplicated by equality comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc

    result = []
    seen_hashable = set()
    seen_unhashable = []
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_equal(item, prev) for prev in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _walk(data, matcher):
    """Recursively transform ``data``.

    ``matcher(value)`` returns a tuple ``(matched, new_value)``. If a node
    matches, its replacement is returned without further descent. Otherwise
    lists, tuples, and dict values are processed recursively, preserving
    container types. Dict keys are never modified.
    """
    matched, new_value = matcher(data)
    if matched:
        return new_value
    if isinstance(data, list):
        return [_walk(item, matcher) for item in data]
    if isinstance(data, tuple):
        return tuple(_walk(item, matcher) for item in data)
    if isinstance(data, dict):
        return {key: _walk(value, matcher) for key, value in data.items()}
    return data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (whose values are processed), or a single
    value. The returned object has the same kind as ``data``.
    """

    def matcher(value):
        return _equal(value, target), replacement

    return _walk(data, matcher)


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict whose keys are either single elements or tuples/frozensets
    of elements (an element group). Every element in a group is mapped to the
    group's associated value. Replacement is not chained: a mapped value is not
    rescanned for further replacement.

    ``data`` may be a list, a dict (whose values are processed), or a single value.
    The returned object has the same kind as ``data``.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    flat = {}
    for key, new_value in mapping.items():
        if isinstance(key, (tuple, frozenset, set)):
            for element in key:
                flat[element] = new_value
        else:
            flat[key] = new_value

    def matcher(value):
        try:
            if value in flat:
                return True, flat[value]
        except TypeError:
            # Unhashable value: fall back to equality search.
            for key, new_value in flat.items():
                if _equal(value, key):
                    return True, new_value
        return False, None

    return _walk(data, matcher)
