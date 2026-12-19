"""Exception types. Their messages are displayed to the user."""


class FSError(Exception):
    """Base class for all user-visible errors."""


class AuthError(FSError):
    """Login failed because of invalid credentials."""


class SessionError(FSError):
    """Session related problem (not logged in, too many clients, busy...)."""


class PermissionDenied(FSError):
    """The current user may not perform the requested operation."""

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileBusyError(FSError):
    """A file or shared resource is locked by another process."""
