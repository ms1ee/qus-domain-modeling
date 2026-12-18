"""Conditional filter for data lists."""


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition(item)`` is truthy.

    The original input is not modified. To drop items that match a rule
    instead of keeping them, pass a negated condition, e.g.
    ``filter_data(data, lambda x: not is_noise(x))``.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]
