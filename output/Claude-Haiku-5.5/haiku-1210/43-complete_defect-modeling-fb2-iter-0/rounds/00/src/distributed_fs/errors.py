"""Common exception type used across the distributed file system."""


class FSError(Exception):
    """Raised for any user-visible failure (permission, missing file, busy lock, ...)."""
