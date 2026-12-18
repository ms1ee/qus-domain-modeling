"""Shared exception types for the service layer."""


class BusinessRuleError(Exception):
    """Rejects an operation with a user-facing message (raised inside transactions)."""
