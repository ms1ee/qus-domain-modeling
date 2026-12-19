"""Conditional filter utility."""


def filter_data(data, condition):
    """Filter a data collection with a custom condition function.

    Items for which ``condition(item)`` is truthy are retained, in their
    original order. Items for which the condition is falsy are dropped.

    Args:
        data: an iterable of items (e.g. a list).
        condition: a callable taking one item and returning a truthy/falsy value.

    Returns:
        A new list containing the retained items.

    Raises:
        TypeError: if ``condition`` is not callable or ``data`` is not iterable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]
