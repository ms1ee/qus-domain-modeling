"""Custom exception types shared across the application."""


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


class BusinessError(Exception):
    """Raised when a business rule is violated. The message is shown to users."""
