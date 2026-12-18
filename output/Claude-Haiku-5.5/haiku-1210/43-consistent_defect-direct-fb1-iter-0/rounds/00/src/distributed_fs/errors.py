"""Exception types with user-facing messages."""


class DFSError(Exception):
    """Base error. ``message`` is shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message

    def __str__(self):
        return self.message


class AuthenticationError(DFSError):
    """Login or session validation failed."""


class MaxClientsError(DFSError):
    """The maximum number of concurrent clients has been reached."""


class PermissionDenied(DFSError):
    """The user lacks permission for an operation."""


class FileNotFound(DFSError):
    """The requested file does not exist."""


class FileExists(DFSError):
    """A file with the same identifier already exists."""


class FileBusyError(DFSError):
    """A resource is locked by another process."""


class InvalidRequest(DFSError):
    """The request arguments are invalid."""
