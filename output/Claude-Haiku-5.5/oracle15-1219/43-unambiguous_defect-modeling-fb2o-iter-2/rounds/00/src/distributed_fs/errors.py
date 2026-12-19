"""User-facing error types for the distributed file system."""


class FSError(Exception):
    """Base error carrying a message that can be shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class PermissionDenied(FSError):
    """Raised when the current user may not perform an operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileNotFound(FSError):
    """Raised when the requested file does not exist."""

    def __init__(self, message="File not found."):
        super().__init__(message)


class FileBusy(FSError):
    """Raised when a resource is locked by another process."""

    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)


class AuthenticationError(FSError):
    """Raised when username/password authentication fails."""

    def __init__(self, message="Invalid username or password."):
        super().__init__(message)


class SessionError(FSError):
    """Raised when an operation requires a valid login session."""

    def __init__(self, message="Not logged in. Please login first."):
        super().__init__(message)
