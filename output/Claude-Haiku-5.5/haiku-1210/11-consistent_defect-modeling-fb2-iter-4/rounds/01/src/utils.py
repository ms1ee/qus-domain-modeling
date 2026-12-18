"""Core data processing utilities.

Provides numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping/replacement.
"""

import numbers


def _ensure_real(value, name):
    """Raise TypeError if value is not a real number (bool excluded)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(
            f"{name} must be a real number, got {type(value).__name__}"
        )


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _ensure_real(a, "a")
    _ensure_real(b, "b")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing the items for which ``condition(item)``
    is truthy, preserving original order.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n):
    """Return a function ``adder(x)`` that returns ``x + n``.

    Raises TypeError if ``n`` is not a real number.
    """
    _ensure_real(n, "n")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    return adder


def extract_unique(data):
    """Return the distinct elements of ``data`` in order of first appearance.

    Each distinct value (by equality) appears exactly once in the result.
    Works for hashable and unhashable elements. The input is not modified.
    Raises TypeError if ``data`` is None or not iterable.
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    for item in items:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            # Unhashable element: fall back to equality-based comparison.
            if any(item == existing for existing in result):
                continue
        result.append(item)
    return result


def _safe_equal(a, b):
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - A list or tuple is processed element by element and returned as the same kind.
    - A dict is returned with its values processed (keys are left unchanged).
    - Any other value is replaced if it equals ``target``.
    A nested value equal to ``target`` as a whole is replaced directly.
    """
    if _safe_equal(data, target):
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


def _lookup(value, mapping):
    """Return (found, new_value) for a hashable value present in mapping."""
    try:
        if value in mapping:
            return True, mapping[value]
    except TypeError:
        pass
    return False, value


def _map_value(value, mapping):
    if isinstance(value, list):
        return [_map_value(item, mapping) for item in value]
    if isinstance(value, tuple):
        return tuple(_map_value(item, mapping) for item in value)
    if isinstance(value, dict):
        return {key: _map_value(val, mapping) for key, val in value.items()}
    found, new_value = _lookup(value, mapping)
    return new_value if found else value


def batch_map_replace(data, mapping):
    """Batch-replace elements of ``data`` according to ``mapping``.

    ``mapping`` is a dict of ``old -> new`` pairs. Every element (at any
    nesting depth) that is a key of ``mapping`` is replaced by its value.
    - A list or tuple is processed element by element and returned as the same kind.
    - A dict is returned with its values processed (keys are left unchanged).
    - A single value is returned mapped if it is a key of ``mapping``.

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    return _map_value(data, mapping)
