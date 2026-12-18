"""Error types raised by the file system. Messages are shown to users as-is."""


class FSError(Exception):
    """Base class for all user-facing errors."""


class AuthError(FSError):
    """Authentication or session error."""


class MaxClientsError(FSError):
    """Maximum number of concurrent clients reached."""

    def __init__(self, message="Maximum number of clients reached."):
        super().__init__(message)


class PermissionDeniedError(FSError):
    """Access control rejected an operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusyError(FSError):
    """A file or resource is locked by another process."""

    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)


class FileMissingError(FSError):
    """Requested file does not exist."""

    def __init__(self, message="File not found."):
        super().__init__(message)


class ValidationError(FSError):
    """Invalid input such as a bad file name or permission level."""
