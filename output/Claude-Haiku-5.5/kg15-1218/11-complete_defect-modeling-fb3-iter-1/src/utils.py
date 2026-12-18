"""Data processing utilities.

Provides the core data processing functions of the platform:

* compare_numbers        - universal numeric comparison
* filter_data            - condition based filtering
* create_adder           - dynamic addition function generator
* extract_unique         - order-preserving de-duplication
* recursive_replace      - replacement inside nested structures
* batch_map_replace      - batch mapping/replacement of element groups
"""

from typing import Any, Callable, Iterable, List


def _is_number(value: Any) -> bool:
    """Return True for int/float values (bool is explicitly excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _safe_equal(left: Any, right: Any) -> bool:
    """Equality check that never raises (falls back to False)."""
    try:
        return bool(left == right)
    except Exception:
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float.
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers expects int or float arguments")
    if a != a or b != b:  # NaN check
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return a new list containing the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        iterator: Iterable = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc
    return [item for item in iterator if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not a number. The returned function raises
        TypeError when called with a non-numeric argument.
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        if not _is_number(x):
            raise TypeError("x must be an int or float")
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given number."
    return adder


def extract_unique(data) -> list:
    """Return the first occurrence of every distinct element of ``data``,
    preserving the original order.

    Unhashable elements (e.g. lists or dicts) are supported as well; they are
    compared with ``==``.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    if data is None or isinstance(data, (str, bytes)):
        raise TypeError("data must be an iterable collection")
    try:
        iterator: Iterable = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable collection") from exc

    result: List[Any] = []
    seen_hashable = set()
    seen_unhashable: List[Any] = []
    for item in iterator:
        try:
            if item in seen_hashable:
                continue
            seen_hashable.add(item)
        except TypeError:
            if any(_safe_equal(item, previous) for previous in seen_unhashable):
                continue
            seen_unhashable.append(item)
        result.append(item)
    return result


def _replace_nested(value: Any, target: Any, replacement: Any) -> Any:
    """Recursively rebuild ``value`` replacing matching leaves."""
    if isinstance(value, dict):
        return {k: _replace_nested(v, target, replacement) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace_nested(v, target, replacement) for v in value]
    if isinstance(value, tuple):
        return tuple(_replace_nested(v, target, replacement) for v in value)
    if _safe_equal(value, target):
        return replacement
    return value


def recursive_replace(data, target, replacement):
    """Replace every occurrence of ``target`` with ``replacement`` inside
    nested data.

    * list  -> returns a new list with elements processed recursively
    * tuple -> returns a new tuple with elements processed recursively
    * dict  -> returns a new dict; values are processed recursively, keys are kept
    * other -> returns ``replacement`` if the value equals ``target``, else the value

    The input object is never modified. Container values are traversed, and
    matching applies to non-container elements.
    """
    if isinstance(data, dict):
        return {k: _replace_nested(v, target, replacement) for k, v in data.items()}
    if isinstance(data, list):
        return [_replace_nested(v, target, replacement) for v in data]
    if isinstance(data, tuple):
        return tuple(_replace_nested(v, target, replacement) for v in data)
    return _replace_nested(data, target, replacement)


def _map_nested(value: Any, mapping: dict) -> Any:
    """Recursively rebuild ``value`` applying ``mapping`` to leaves."""
    if isinstance(value, dict):
        return {k: _map_nested(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_map_nested(v, mapping) for v in value]
    if isinstance(value, tuple):
        return tuple(_map_nested(v, mapping) for v in value)
    try:
        if value in mapping:
            return mapping[value]
    except TypeError:
        # Unhashable leaf: cannot be a mapping key.
        pass
    return value


def batch_map_replace(data, mapping):
    """Map many elements at once using ``mapping`` (a dict of old -> new).

    * list  -> returns a new list where each element found in ``mapping`` is
               replaced by its mapped value
    * tuple -> returns a new tuple with the same behaviour
    * dict  -> returns a new dict; values are mapped, keys are kept
    * other -> returns the mapped value if present in ``mapping``, else the value

    Nested lists/dicts/tuples are processed recursively. The input is not modified.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    if isinstance(data, dict):
        return {k: _map_nested(v, mapping) for k, v in data.items()}
    if isinstance(data, list):
        return [_map_nested(v, mapping) for v in data]
    if isinstance(data, tuple):
        return tuple(_map_nested(v, mapping) for v in data)
    return _map_nested(data, mapping)
