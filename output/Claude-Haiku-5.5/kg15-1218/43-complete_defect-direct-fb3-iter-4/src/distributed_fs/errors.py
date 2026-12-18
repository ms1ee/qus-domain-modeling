"""Exception types shared by all modules."""


class FSError(Exception):
    """A user-visible error. ``message`` is shown to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class PermissionDenied(FSError):
    """Raised when the current user lacks the required permission."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)
