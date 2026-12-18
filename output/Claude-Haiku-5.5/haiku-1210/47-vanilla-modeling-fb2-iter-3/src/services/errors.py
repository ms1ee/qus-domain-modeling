"""Shared service-layer exceptions."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to roll back and report a user-friendly message."""
