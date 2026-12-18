"""Conditional filter for data lists."""

from collections.abc import Iterable


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    Items that meet the condition are retained. To drop items that meet a
    condition (e.g. for data cleaning), pass a negated condition, such as
    ``lambda x: not is_noise(x)`` ... or equivalently ``lambda x: not bad(x)``.

    The original input is never modified.
    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, Iterable):
        raise TypeError("data must be an iterable")
    return [item for item in data if condition(item)]
