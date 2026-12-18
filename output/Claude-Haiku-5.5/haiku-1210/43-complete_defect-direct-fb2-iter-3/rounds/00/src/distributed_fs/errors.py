"""User-facing error types used across the file system."""


class FSError(Exception):
    """Base class for errors whose message is shown to the user."""

    default_message = "File system error."

    def __init__(self, message=None):
        super().__init__(message if message else self.default_message)


class AuthError(FSError):
    default_message = "Invalid username or password."


class SessionLimitError(FSError):
    default_message = "Maximum number of clients reached."


class PermissionDenied(FSError):
    default_message = "Permission denied."


class FileBusyError(FSError):
    default_message = "File is being written by another process, please retry later."


class FileNotFound(FSError):
    default_message = "File not found."


class FileAlreadyExists(FSError):
    default_message = "File already exists."


class InvalidArgument(FSError):
    default_message = "Invalid argument."


class FileTooLarge(FSError):
    default_message = "File exceeds the 500KB size limit."


class StorageError(FSError):
    default_message = "Storage error."
