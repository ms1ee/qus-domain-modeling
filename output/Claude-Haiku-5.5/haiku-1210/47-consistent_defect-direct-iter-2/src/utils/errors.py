"""Custom exception types shared by the data and service layers."""


class DatabaseError(Exception):
    """A database operation failed (connection, SQL or constraint error)."""


class BusinessError(Exception):
    """A business rule was violated. The message is safe to show to the user."""
