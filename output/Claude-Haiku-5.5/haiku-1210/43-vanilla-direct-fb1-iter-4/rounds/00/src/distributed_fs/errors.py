"""User-facing exception types. Messages are printed directly to the user."""


class FSError(Exception):
    """Base class for all file system errors."""

    default_message = "File system error."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class PermissionDenied(FSError):
    default_message = "Permission denied."


class NotLoggedIn(FSError):
    default_message = "Please login first."


class NotFound(FSError):
    default_message = "File not found."


class FileBusy(FSError):
    default_message = "File is being written by another process. Please retry later."


class InvalidInput(FSError):
    default_message = "Invalid input."
