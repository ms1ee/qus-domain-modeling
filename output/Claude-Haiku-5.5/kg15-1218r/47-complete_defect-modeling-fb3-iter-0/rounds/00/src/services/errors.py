"""Application-level exceptions."""


class BusinessRuleError(Exception):
    """Raised when a business rule prevents an operation from completing."""
