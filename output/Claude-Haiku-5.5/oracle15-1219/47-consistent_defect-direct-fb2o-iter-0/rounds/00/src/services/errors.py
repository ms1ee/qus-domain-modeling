"""Shared exception types for the service layer."""


class BusinessRuleError(Exception):
    """A business rule prevented the operation. The message is safe to show to users."""
