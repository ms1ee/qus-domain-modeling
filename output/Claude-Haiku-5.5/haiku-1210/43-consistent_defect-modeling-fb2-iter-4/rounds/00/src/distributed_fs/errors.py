"""Error types used throughout the file system."""

BUSY_MESSAGE = "File is being written by another process, please retry later."


class FSError(Exception):
    """Base class for user-facing errors. The message is shown directly."""


class PermissionDeniedError(FSError):
    """Raised when the permission check fails."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class CapacityError(FSError):
    """Raised when the maximum number of clients is reached."""


class FileBusyError(FSError):
    """Raised when a resource is locked by another process."""


class AuthError(FSError):
    """Raised on authentication failure."""
