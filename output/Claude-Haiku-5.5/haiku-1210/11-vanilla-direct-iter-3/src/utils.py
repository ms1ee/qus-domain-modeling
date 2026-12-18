"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder creation,
order-preserving unique extraction, recursive replacement, and batch mapping.
"""

from numbers import Real


def _is_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 1 if a > b, and 0 if they are equal.
    Raises TypeError if either argument is not a real number.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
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

    Raises TypeError if ``n`` is not a real number.
    """
    if not _is_number(n):
        raise TypeError("n must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return a list of unique elements from ``data`` in first-occurrence order.

    Works with unhashable elements as well as hashable ones.
    Raises TypeError if ``data`` is not iterable.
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
            # Unhashable item: fall back to equality checks.
            if item in result:
                continue
        result.append(item)
    return result


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - A list is returned as a new list with each element processed.
    - A tuple is returned as a new tuple with each element processed.
    - A dict is returned as a new dict whose values are processed (keys are kept).
    - Any other value is replaced by ``replacement`` if it equals ``target``,
      otherwise returned unchanged.
    """
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if isinstance(data, dict):
        return {
            key: recursive_replace(value, target, replacement)
            for key, value in data.items()
        }
    if _equals(data, target):
        return replacement
    return data


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping``.

    ``mapping`` may be a dict of ``{old: new}`` or an iterable of ``(old, new)``
    pairs. ``data`` may be a list, a tuple, a dict (values are processed), or a
    single value. The same kind of structure is returned. Values not present in
    the mapping are left unchanged. Mappings are applied in a single pass, so a
    replaced value is never mapped again.
    """
    pairs = _normalize_mapping(mapping)
    return _map_value(data, pairs)


def _normalize_mapping(mapping):
    """Convert mapping into a list of (old, new) pairs."""
    if isinstance(mapping, dict):
        return list(mapping.items())
    try:
        pairs = []
        for pair in mapping:
            old, new = pair
            pairs.append((old, new))
        return pairs
    except (TypeError, ValueError) as exc:
        raise TypeError("mapping must be a dict or an iterable of (old, new) pairs") from exc


def _map_value(value, pairs):
    if isinstance(value, list):
        return [_map_value(item, pairs) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, pairs) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(item, pairs) for key, item in value.items()}
    for old, new in pairs:
        if _equals(value, old):
            return new
    return value


def _equals(a, b):
    """Equality check that never raises and treats bool/int strictly by type."""
    if type(a) is not type(b) and (isinstance(a, bool) or isinstance(b, bool)):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive
        return False
