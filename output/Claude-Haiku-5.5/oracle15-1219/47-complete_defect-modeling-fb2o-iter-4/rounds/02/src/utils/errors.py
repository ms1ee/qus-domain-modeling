"""Custom exception types used across the application."""


class DatabaseError(Exception):
    """A database problem with a user-friendly message."""


class BusinessError(Exception):
    """A violation of a business rule with a user-friendly message."""
