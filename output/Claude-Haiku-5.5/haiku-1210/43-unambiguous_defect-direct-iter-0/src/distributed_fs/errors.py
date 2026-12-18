"""Common exception types used across the distributed file system."""


class ProxyError(Exception):
    """Raised for user-facing errors (permission, missing file, busy system, ...)."""
