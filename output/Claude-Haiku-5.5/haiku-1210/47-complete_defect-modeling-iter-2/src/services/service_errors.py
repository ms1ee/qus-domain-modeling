"""Exceptions used by the service layer."""


class BusinessRuleError(Exception):
    """Raised inside a service operation when a business rule is violated."""
