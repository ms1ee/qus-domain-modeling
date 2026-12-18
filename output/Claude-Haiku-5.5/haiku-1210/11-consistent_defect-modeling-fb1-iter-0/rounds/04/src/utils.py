"""Core data processing utilities.

Provides the functional building blocks of the Data Processing Module:
numeric comparison, conditional filtering, dynamic adder generation,
unique element extraction, recursive replacement and batch mapping.
"""

from typing import Any, Callable, Iterable, List, Tuple

_CONTAINER_TYPES = (list, tuple, dict)
_GROUP_TYPES = (tuple, list, set, frozenset)


def _is_number(value: Any) -> bool:
    """Return True for int/float values (bool is excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same_value(a: Any, b: Any) -> bool:
    """Equality check used for replacement matching.

    Never raises. Booleans only match booleans, so that True does not
    get replaced when looking for 1 (and vice versa).
    """
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    try:
        return bool(a == b)
    except Exception:  # pragma: no cover - defensive for exotic types
        return False


def compare_numbers(a, b) -> int:
    """Compare two numbers.

    Returns -1 if a < b, 0 if a == b, and 1 if a > b.

    Raises:
        TypeError: if either argument is not an int or float (bool excluded).
        ValueError: if either argument is NaN.
    """
    if not _is_number(a) or not _is_number(b):
        raise TypeError("compare_numbers requires int or float arguments")
    if a != a or b != b:  # NaN is the only value not equal to itself
        raise ValueError("NaN values cannot be compared")
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def filter_data(data, condition) -> list:
    """Return the items of ``data`` for which ``condition(item)`` is truthy.

    Items that satisfy the condition are retained, the others are dropped.
    The original input is never modified.

    Raises:
        TypeError: if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]


def create_adder(n) -> Callable[[Any], Any]:
    """Create and return a function ``add(x)`` that returns ``x + n``.

    Raises:
        TypeError: if ``n`` is not an int or float (bool excluded).
    """
    if not _is_number(n):
        raise TypeError("n must be an int or float")

    def adder(x):
        return x + n

    adder.__name__ = f"add_{n}"
    adder.__doc__ = f"Add {n} to the given value."
    return adder


def extract_unique(data) -> list:
    """Return elements that occur exactly once in ``data``, keeping order.

    Works with unhashable elements (such as dicts or lists) through a
    fallback linear comparison.

    Raises:
        TypeError: if ``data`` is not iterable.
    """
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc

    try:
        counter = {}
        for item in items:
            counter[item] = counter.get(item, 0) + 1
        return [item for item in items if counter[item] == 1]
    except TypeError:
        # Unhashable elements present: fall back to equality-based counting.
        counts = [sum(1 for other in items if _same_value(other, item)) for item in items]
        return [item for item, count in zip(items, counts) if count == 1]


def _transform(data: Any, matcher: Callable[[Any], Tuple[bool, Any]]) -> Any:
    """Recursively transform ``data`` using ``matcher``.

    ``matcher(value)`` returns ``(matched, new_value)``. When a value matches,
    it is replaced by ``new_value`` and its children are not visited. Lists,
    tuples and dict values are traversed; dict keys are never altered.
    Containers keep their kind.
    """

    def walk(value: Any) -> Any:
        matched, new_value = matcher(value)
        if matched:
            return new_value
        return walk_children(value)

    def walk_children(value: Any) -> Any:
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, tuple):
            return tuple(walk(item) for item in value)
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        return value

    if isinstance(data, _CONTAINER_TYPES):
        # The top-level container itself is always processed element-wise.
        return walk_children(data)
    return walk(data)


def recursive_replace(data, target, replacement):
    """Recursively replace every element equal to ``target`` with ``replacement``.

    ``data`` may be a list, a dict (only its values are processed), a tuple,
    or a single value. The same kind of object is returned. Nested containers
    are traversed recursively. The input is not modified.
    """

    def matcher(value: Any) -> Tuple[bool, Any]:
        if _same_value(value, target):
            return True, replacement
        return False, value

    return _transform(data, matcher)


def _find_mapping(value: Any, mapping: dict) -> Tuple[bool, Any]:
    """Find the replacement for ``value`` in ``mapping``.

    Plain keys are matched by type-aware equality. A key that is a group
    (tuple, list, set or frozenset) matches every member of the group.
    Exact plain-key matches take priority over group matches.
    """
    for key, new_value in mapping.items():
        if not isinstance(key, _GROUP_TYPES) and _same_value(key, value):
            return True, new_value
    for key, new_value in mapping.items():
        if isinstance(key, _GROUP_TYPES):
            if any(_same_value(member, value) for member in key):
                return True, new_value
    return False, value


def batch_map_replace(data, mapping):
    """Replace elements according to ``mapping``.

    ``mapping`` is a dict of old -> new. A key may also be a group (tuple,
    list, set or frozenset) whose members all map to the same new value.
    Every element is replaced in a single pass (replacements are not
    chained). ``data`` may be a list, a dict (only its values are processed),
    a tuple, or a single value. The same kind of object is returned. The
    input is not modified.

    Raises:
        TypeError: if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def matcher(value: Any) -> Tuple[bool, Any]:
        return _find_mapping(value, mapping)

    return _transform(data, matcher)
