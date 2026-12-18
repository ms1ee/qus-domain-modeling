"""Conditional filter for data lists."""


def filter_data(data, condition):
    """Return a new list containing only the items for which ``condition`` is truthy.

    ``condition`` must be callable and receives a single item. The original
    input is not modified. To drop items that match a rule (e.g. noisy log
    lines), pass a condition that returns False for those items.

    Raises TypeError if ``data`` is not iterable or ``condition`` is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    try:
        items = list(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable") from exc
    return [item for item in items if condition(item)]
