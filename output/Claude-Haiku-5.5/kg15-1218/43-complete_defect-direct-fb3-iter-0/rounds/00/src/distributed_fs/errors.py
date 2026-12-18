"""Exception types used across the file system."""


class FSError(Exception):
    """Base error; its message is shown to the user as-is."""


class PermissionDenied(FSError):
    """Raised when the current user may not perform an operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)
