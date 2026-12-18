"""Conditional filtering utilities."""


def filter_data(data, condition):
    """Return a new list containing only the items of ``data`` for which
    ``condition(item)`` is truthy. The original order is preserved.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be iterable") from exc
    return [item for item in iterator if condition(item)]
