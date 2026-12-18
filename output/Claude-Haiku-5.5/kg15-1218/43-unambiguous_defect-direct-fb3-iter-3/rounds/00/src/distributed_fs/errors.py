"""Exception types used across the distributed file system."""


class DFSError(Exception):
    """User-facing error carrying a status code."""

    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


class PermissionDenied(DFSError):
    """Raised when the current user lacks the required permission."""

    def __init__(self, message="Permission denied."):
        super().__init__(message, 403)


class FileBusyError(DFSError):
    """Raised when a resource is locked by another process."""

    def __init__(self, message="File is being written by another process, please retry later."):
        super().__init__(message, 409)
