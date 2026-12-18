"""Conditional Filter."""


def filter_data(data, condition):
    """Return a list of items from ``data`` for which ``condition(item)`` is truthy.

    Raises TypeError if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if data is None or isinstance(data, (int, float, bool)):
        raise TypeError("data must be an iterable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]
