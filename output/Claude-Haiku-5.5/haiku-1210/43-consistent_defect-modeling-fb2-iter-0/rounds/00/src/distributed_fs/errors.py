"""Error types. str(exception) is the user-facing message."""


class FSError(Exception):
    default_message = "File system error."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class PermissionDeniedError(FSError):
    default_message = "Permission denied."


class MaxClientsError(FSError):
    default_message = "Maximum number of clients reached."


class AuthenticationError(FSError):
    default_message = "Login failed: invalid username or password."


class SessionError(FSError):
    default_message = "Not logged in. Use: login <username> <password>"


class FileBusyError(FSError):
    default_message = "File is being written by another process, please retry later."


class FileNotFoundFSError(FSError):
    default_message = "File not found."


class FileExistsFSError(FSError):
    default_message = "File already exists."


class ValidationError(FSError):
    default_message = "Invalid input."


class StorageError(FSError):
    default_message = "No storage server is available."
