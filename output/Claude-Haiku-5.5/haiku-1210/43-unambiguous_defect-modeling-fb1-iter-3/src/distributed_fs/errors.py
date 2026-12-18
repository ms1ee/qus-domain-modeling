"""Exception types with user-facing messages."""


class FSError(Exception):
    """Base error whose message is shown to the user."""


class PermissionDenied(FSError):
    """Raised when the requester lacks the required permission."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusy(FSError):
    """Raised when another process holds the write lock of a file."""

    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)
