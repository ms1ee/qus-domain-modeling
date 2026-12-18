"""Conditional filter for data lists."""


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable of items (list, tuple, generator, ...).
        condition: a callable that accepts one item and returns a truthy value.

    Returns:
        A new list with the retained items, in original order.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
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
