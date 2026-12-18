"""Data processing utilities.

Public API:
    compare_numbers(a, b) -> int
    filter_data(data, condition) -> list
    create_adder(n) -> callable(x)
    extract_unique(data) -> list
    recursive_replace(data, target, replacement)
    batch_map_replace(data, mapping)
"""

import numbers


def _check_real(value, name):
    """Raise TypeError/ValueError unless value is a finite-or-inf real number (not bool)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    if value != value:  # NaN check
        raise ValueError(f"{name} must not be NaN")


def compare_numbers(a, b):
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, 1 if a > b.
    Raises TypeError for non-numeric input and ValueError for NaN.
    """
    _check_real(a, "a")
    _check_real(b, "b")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition):
    """Return a new list containing items of ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n):
    """Return a function that adds the fixed number ``n`` to its argument."""
    _check_real(n, "n")

    def adder(x):
        return x + n

    adder.__doc__ = f"Add {n} to x."
    return adder


def extract_unique(data):
    """Return unique elements of ``data`` in order of first occurrence.

    Works with unhashable elements as well (falls back to equality comparison).
    """
    if data is None:
        raise TypeError("data must be an iterable, got None")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    result = []
    seen_hashable = set()
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
            result.append(item)
        except TypeError:
            # Unhashable element: compare by equality against already collected items.
            if any(item == existing for existing in result):
                continue
            result.append(item)
    return result


def _matches(item, target):
    """Equality check that does not treat bool and int/float as interchangeable."""
    if isinstance(item, bool) != isinstance(target, bool):
        return False
    try:
        return bool(item == target)
    except Exception:
        return False


def recursive_replace(data, target, replacement):
    """Recursively replace every occurrence of ``target`` with ``replacement``.

    - list: returns a new list with elements processed.
    - tuple: returns a new tuple with elements processed.
    - dict: returns a new dict whose values are processed (keys are kept as-is).
    - any other value: returned as ``replacement`` if equal to ``target``, else unchanged.

    The input is not mutated.
    """
    if isinstance(data, dict):
        return {key: recursive_replace(value, target, replacement) for key, value in data.items()}
    if isinstance(data, list):
        return [recursive_replace(item, target, replacement) for item in data]
    if isinstance(data, tuple):
        return tuple(recursive_replace(item, target, replacement) for item in data)
    if _matches(data, target):
        return replacement
    return data


def _map_leaf(value, mapping):
    """Look up a single value in mapping; return the mapped value or the value itself."""
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable value: fall back to equality scan.
        for key, mapped in mapping.items():
            if _matches(value, key):
                return mapped
    return value


def batch_map_replace(data, mapping):
    """Map values in ``data`` according to ``mapping`` ({old: new}).

    - list / tuple: each element is mapped (nested containers are processed recursively).
    - dict: values are mapped (keys are kept as-is).
    - single value: returned mapped if present in mapping, else unchanged.

    Raises TypeError if ``mapping`` is not a dict.
    The input is not mutated.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    if isinstance(data, dict):
        return {key: batch_map_replace(value, mapping) for key, value in data.items()}
    if isinstance(data, list):
        return [batch_map_replace(item, mapping) for item in data]
    if isinstance(data, tuple):
        return tuple(batch_map_replace(item, mapping) for item in data)
    return _map_leaf(data, mapping)
