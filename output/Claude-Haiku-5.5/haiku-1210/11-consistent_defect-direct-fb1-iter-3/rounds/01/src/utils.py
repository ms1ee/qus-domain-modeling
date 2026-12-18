"""Data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder
generation, unique element extraction, recursive replacement and
batch mapping/replacement.
"""

from collections import Counter
from numbers import Real


def _is_real_number(value):
    """Return True for real numeric values, excluding booleans."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _as_iterable(data, name="data"):
    """Ensure ``data`` is iterable and return it as a list."""
    if isinstance(data, (str, bytes)):
        raise TypeError(f"{name} must be a list-like iterable, not a string")
    try:
        return list(data)
    except TypeError as exc:
        raise TypeError(f"{name} must be a list-like iterable") from exc


def compare_numbers(a, b):
    """Compare two real numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not a real number.
        ValueError: if either argument is NaN.
    """
    if not _is_real_number(a) or not _is_real_number(b):
        raise TypeError("compare_numbers requires real numeric arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Drop the items of ``data`` for which ``condition(item)`` is truthy.

    Items that meet the condition are removed (e.g. dirty records or
    unwanted log lines); the remaining items are returned in original order.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = _as_iterable(data)
    return [item for item in items if not condition(item)]


def create_adder(n):
    """Create a function that adds the fixed number ``n`` to its argument.

    Raises:
        TypeError: if ``n`` is not a real number.
    """
    if not _is_real_number(n):
        raise TypeError("adder offset must be a real number")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return elements that occur exactly once in ``data``, keeping order."""
    items = _as_iterable(data)
    try:
        counts = Counter(items)
        return [item for item in items if counts[item] == 1]
    except TypeError:
        # Fallback for unhashable elements: use equality-based counting.
        return [
            item
            for index, item in enumerate(items)
            if sum(1 for other in items if other == item) == 1
        ]


def _transform(data, scalar_fn):
    """Apply ``scalar_fn`` to every non-container leaf value of ``data``.

    ``scalar_fn(value)`` returns a tuple ``(matched, new_value)``.
    Lists, tuples and dict values are recursed into (dict keys are kept),
    and the returned structure has the same kind as the input.
    """
    if isinstance(data, dict):
        return {key: _transform(value, scalar_fn) for key, value in data.items()}
    if isinstance(data, list):
        return [_transform(value, scalar_fn) for value in data]
    if isinstance(data, tuple):
        return tuple(_transform(value, scalar_fn) for value in data)
    matched, new_value = scalar_fn(data)
    return new_value if matched else data


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (its values are processed, keys are kept),
    or a single value. The returned object has the same kind as the input.
    """

    def scalar_fn(value):
        try:
            return bool(value == target), replacement
        except Exception:  # pragma: no cover - defensive for exotic types
            return False, value

    return _transform(data, scalar_fn)


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping`` in a single pass.

    ``mapping`` is either a dict ``{old: new}`` or an iterable of
    ``(old, new)`` pairs. Replacement values are not mapped again.
    ``data`` may be a list, a dict (values are processed) or a single value,
    and the returned object has the same kind as the input.

    Raises:
        TypeError: if ``mapping`` is not a dict or iterable of pairs.
        ValueError: if a mapping entry is not a 2-element pair.
    """
    if isinstance(mapping, dict):
        pairs = list(mapping.items())
    else:
        if isinstance(mapping, (str, bytes)):
            raise TypeError("mapping must be a dict or an iterable of pairs")
        try:
            raw_pairs = list(mapping)
        except TypeError as exc:
            raise TypeError("mapping must be a dict or an iterable of pairs") from exc
        pairs = []
        for pair in raw_pairs:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError("each mapping entry must be an (old, new) pair")
            pairs.append((pair[0], pair[1]))

    hashable_map = {}
    unhashable_pairs = []
    for old, new in pairs:
        try:
            hash(old)
        except TypeError:
            unhashable_pairs.append((old, new))
        else:
            hashable_map[old] = new  # later entries override earlier ones

    def scalar_fn(value):
        try:
            if value in hashable_map:
                return True, hashable_map[value]
        except TypeError:
            pass  # value is unhashable; fall through to equality scan
        for old, new in unhashable_pairs:
            if value == old:
                return True, new
        return False, value

    return _transform(data, scalar_fn)
