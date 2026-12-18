"""Exception types used across the file system."""


class FSError(Exception):
    """Base error; ``message`` is the user-facing text."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class NotLoggedIn(FSError):
    pass


class AuthenticationError(FSError):
    pass


class PermissionDenied(FSError):
    pass


class FileNotFound(FSError):
    pass


class FileBusy(FSError):
    pass


class InvalidArgument(FSError):
    pass
