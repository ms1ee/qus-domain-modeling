"""Application-specific exception types."""


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class BusinessRuleError(Exception):
    """Raised when a business rule rejects an operation."""
