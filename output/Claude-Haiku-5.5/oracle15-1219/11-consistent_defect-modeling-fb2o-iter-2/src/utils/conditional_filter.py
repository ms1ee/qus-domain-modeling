"""Conditional filter.

The function keeps the items for which ``condition`` returns a truthy value.
To drop the items that meet a criterion, pass the negated predicate, e.g.
``filter_data(data, lambda x: not is_noise(x))``.
"""

from typing import Any, Callable, List

from src.utils._common import ensure_iterable


def filter_data(data, condition: Callable[[Any], Any]) -> list:
    if not callable(condition):
        raise TypeError("condition must be callable")
    items = ensure_iterable(data, "data")
    return [item for item in items if condition(item)]
