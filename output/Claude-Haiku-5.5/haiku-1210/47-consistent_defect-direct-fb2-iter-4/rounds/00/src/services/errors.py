"""Shared exception types for the service layer."""


class BusinessRuleError(Exception):
    """A business rule was violated. The message is safe to show to the user."""
