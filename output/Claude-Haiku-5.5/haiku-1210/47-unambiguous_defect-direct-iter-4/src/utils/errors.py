"""Custom exception types shared across the application."""


class DatabaseError(Exception):
    """Raised when a database operation fails in a recoverable way."""


class BusinessError(Exception):
    """Raised when a business rule rejects an operation."""
