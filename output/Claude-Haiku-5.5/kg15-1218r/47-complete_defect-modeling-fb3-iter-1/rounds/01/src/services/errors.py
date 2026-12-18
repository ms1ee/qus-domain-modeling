"""Shared exception types for the service layer."""


class BusinessRuleError(Exception):
    """Raised when a business rule prevents an operation (message is user-facing)."""
