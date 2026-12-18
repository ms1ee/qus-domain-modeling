"""Exception hierarchy used across the distributed file system."""


class DFSError(Exception):
    """Base class for expected, user-facing errors."""


class PermissionDenied(DFSError, PermissionError):
    """The current user lacks the rights required for an operation."""


class FileNotFound(DFSError, FileNotFoundError):
    """The requested file does not exist or cannot be found."""


class FileExists(DFSError, FileExistsError):
    """A file with the same identifier already exists."""


class FileBusy(DFSError):
    """A resource is locked by another process."""


class InvalidInput(DFSError, ValueError):
    """Invalid user supplied argument."""


class NotLoggedIn(DFSError):
    """The operation requires an active session."""


class AuthenticationFailed(DFSError):
    """Login credentials were rejected."""


class MaxClientsReached(DFSError):
    """The maximum number of concurrently connected clients was reached."""


class IntegrityError(DFSError):
    """Stored data failed its integrity check and cannot be trusted."""


class StorageError(DFSError):
    """A storage server operation could not be completed."""
