"""Shared exception types for the service layer."""


class BusinessError(Exception):
    """A business rule was violated. The message is shown to the user."""
