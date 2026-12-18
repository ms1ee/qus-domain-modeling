"""Conditional filtering utilities."""


def filter_data(data, condition):
    """Return a new list containing elements of ``data`` for which ``condition(x)`` is truthy.

    Raises TypeError if ``data`` is not a list/tuple or ``condition`` is not callable.
    """
    if not isinstance(data, (list, tuple)):
        raise TypeError(f"filter_data: 'data' must be a list or tuple, got {type(data).__name__}")
    if not callable(condition):
        raise TypeError("filter_data: 'condition' must be callable")
    return [item for item in data if condition(item)]
