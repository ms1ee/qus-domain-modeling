"""Conditional filtering."""


def filter_data(data, condition):
    """Return a new list of items in data for which condition(item) is truthy.

    Raises TypeError if data is not a list/tuple or condition is not callable.
    """
    if not callable(condition):
        raise TypeError("condition must be callable")
    if not isinstance(data, (list, tuple)):
        raise TypeError("data must be a list or tuple")
    return [item for item in data if condition(item)]
