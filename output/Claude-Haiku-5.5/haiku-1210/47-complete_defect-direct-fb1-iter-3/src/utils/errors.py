"""Application-level exception types."""


class BusinessError(Exception):
    """Raised when a business rule or permission check prevents an operation."""
