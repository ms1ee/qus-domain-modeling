"""Exception types used across the file system. Messages are shown to users."""


class FSError(Exception):
    """Base class for all user-visible file system errors."""


class AuthError(FSError):
    """Authentication failure or missing login session."""


class MaxClientsError(FSError):
    """The maximum number of simultaneously connected clients was reached."""


class PermissionDenied(FSError):
    """The current user is not allowed to perform the operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusy(FSError):
    """A file or resource is locked by another process."""


class FileNotFound(FSError):
    """The requested file does not exist."""


class InvalidArgument(FSError):
    """Invalid user input."""
