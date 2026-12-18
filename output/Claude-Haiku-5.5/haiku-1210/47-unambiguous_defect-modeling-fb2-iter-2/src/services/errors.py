"""Shared exception types for the service layer."""


class BusinessError(Exception):
    """Raised when a business rule rejects an operation. The message is shown to the user."""
