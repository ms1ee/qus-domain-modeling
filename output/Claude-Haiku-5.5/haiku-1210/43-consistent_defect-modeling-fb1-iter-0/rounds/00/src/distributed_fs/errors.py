"""Exception types used across the distributed file system."""


class FSError(Exception):
    """User-facing error. The message is printed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class PermissionDenied(FSError):
    """Raised when the permission verification fails."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusyError(FSError):
    """Raised when a resource lock cannot be obtained."""


class StorageError(FSError):
    """Raised when storage servers cannot satisfy a request."""
