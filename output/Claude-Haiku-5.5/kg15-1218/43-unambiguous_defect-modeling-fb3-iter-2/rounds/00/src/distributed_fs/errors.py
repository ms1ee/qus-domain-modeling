"""Error types shared across the system."""


class FSError(Exception):
    """User-visible failure. The message is printed as-is."""


class PermissionDenied(FSError):
    """Raised when the access permission check fails."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)
