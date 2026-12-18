"""Conditional filtering of data lists."""


def filter_data(data, condition):
    """Return a new list containing only the items for which condition(item) is truthy.

    Args:
        data: an iterable of data items.
        condition: a callable taking one item and returning a boolean-like value.

    Returns:
        A new list with the items that satisfy the condition, in original order.

    Raises:
        TypeError: if condition is not callable or data is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in iterator if condition(item)]
