"""Shared exception types."""


class BusinessError(Exception):
    """Raised when a business rule prevents an operation. The message is user-facing."""
