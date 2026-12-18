"""Exception types shared by all modules."""


class FSError(Exception):
    """Base error carrying a user-facing message."""


class PermissionDenied(FSError):
    """Raised when the current user lacks the required access right."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)
