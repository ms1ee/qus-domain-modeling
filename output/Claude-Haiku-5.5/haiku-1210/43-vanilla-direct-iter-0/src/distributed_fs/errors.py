"""Exception types used across the distributed file system.

The message of each exception is shown to the user as-is.
"""


class FSError(Exception):
    """Base class for all file system errors."""


class AuthError(FSError):
    """Raised when login credentials are invalid."""


class PermissionDeniedError(FSError):
    """Raised when the current user may not perform an operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class NotFoundError(FSError):
    """Raised when a file cannot be found."""


class SessionError(FSError):
    """Raised for session related problems (no login, too many clients...)."""


class BusyError(FSError):
    """Raised when a file is locked by another process."""


class ValidationError(FSError):
    """Raised for invalid arguments or states."""
