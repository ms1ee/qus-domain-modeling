"""Shared service-layer exceptions."""


class BusinessError(Exception):
    """A business rule was violated. The message is shown to the user."""
