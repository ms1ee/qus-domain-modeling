"""User-visible error types for the distributed file system."""


class FSError(Exception):
    """Base class for errors that should be shown to the user."""

    default_message = "An error occurred."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class PermissionDeniedError(FSError):
    default_message = "Permission denied."


class FileNotFoundFSError(FSError):
    default_message = "File not found."


class FileExistsFSError(FSError):
    default_message = "File already exists."


class FileBusyError(FSError):
    default_message = "File is being written by another process, please retry later."


class NotLoggedInError(FSError):
    default_message = "Please login first."


class InvalidInputError(FSError):
    default_message = "Invalid input."


class StorageError(FSError):
    default_message = "Storage error."
