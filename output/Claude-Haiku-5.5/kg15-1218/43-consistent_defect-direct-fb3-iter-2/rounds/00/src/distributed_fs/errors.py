"""Error types shared by all layers. Messages are user-facing."""


class FSError(Exception):
    """Base error for file system operations."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class PermissionDenied(FSError):
    """Raised when the current user lacks permission for an operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusyError(FSError):
    """Raised when a resource is locked by another process."""

    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)
