"""Conditional Filter: keeps data items that satisfy a condition function."""


def filter_data(data, condition):
    """Filter a data list with a custom condition.

    Each item for which ``condition(item)`` is truthy is retained, in the
    original order. Items for which the condition is falsy are dropped.

    Args:
        data: an iterable of data items.
        condition: a callable taking one item and returning a truth value.

    Returns:
        A new list containing the retained items.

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
