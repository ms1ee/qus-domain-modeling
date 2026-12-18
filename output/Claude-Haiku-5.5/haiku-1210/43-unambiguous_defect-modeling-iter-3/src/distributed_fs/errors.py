"""Error types carrying status codes and user-facing messages."""


class FSError(Exception):
    """Base class for all expected file system errors."""

    status_code = 500
    default_message = "Internal error."

    def __init__(self, message=None):
        self.message = message or self.default_message
        super().__init__(self.message)


class NotLoggedIn(FSError):
    status_code = 401
    default_message = "Please log in first."


class AuthError(FSError):
    status_code = 401
    default_message = "Invalid username or password."


class PermissionDenied(FSError):
    status_code = 403
    default_message = "Permission denied."


class FileNotFound(FSError):
    status_code = 404
    default_message = "File not found."


class FileExists(FSError):
    status_code = 409
    default_message = "File already exists."


class FileBusy(FSError):
    status_code = 423
    default_message = "File is being written by another process, please retry later."


class InvalidArgument(FSError):
    status_code = 400
    default_message = "Invalid argument."


class MaxClientsError(FSError):
    status_code = 503
    default_message = "Maximum number of clients reached."


class StorageUnavailable(FSError):
    status_code = 503
    default_message = "No storage server is available."
