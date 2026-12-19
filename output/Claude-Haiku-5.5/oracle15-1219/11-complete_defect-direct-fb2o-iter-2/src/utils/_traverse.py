"""Generic recursive traversal used by the replacement utilities."""

from typing import Any, Callable


def transform(data: Any, matches: Callable[[Any], bool], replace: Callable[[Any], Any]) -> Any:
    """Recursively transform ``data``.

    - If a node matches, it is replaced by ``replace(node)`` and not descended into.
    - Lists and tuples are rebuilt with the same container type.
    - Dict values are processed; keys are left unchanged.
    - Any other value is returned unchanged if it does not match.
    """
    if matches(data):
        return replace(data)
    if isinstance(data, list):
        return [transform(item, matches, replace) for item in data]
    if isinstance(data, tuple):
        return tuple(transform(item, matches, replace) for item in data)
    if isinstance(data, dict):
        return {key: transform(value, matches, replace) for key, value in data.items()}
    return data
