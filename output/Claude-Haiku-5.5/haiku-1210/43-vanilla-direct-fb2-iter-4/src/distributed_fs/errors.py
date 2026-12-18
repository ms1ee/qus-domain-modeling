"""Exception types used across the distributed file system."""


class DFSError(Exception):
    """Base error. Its message is shown to the user."""

    DEFAULT_MESSAGE = "Error."

    def __init__(self, message=None):
        super().__init__(message or self.DEFAULT_MESSAGE)


class PermissionDenied(DFSError):
    DEFAULT_MESSAGE = "Permission denied."


class FileNotFound(DFSError):
    DEFAULT_MESSAGE = "File not found."


class BusyError(DFSError):
    DEFAULT_MESSAGE = "File is being written by another process. Please retry later."


class AuthError(DFSError):
    DEFAULT_MESSAGE = "Login failed: invalid username or password."


class SessionError(DFSError):
    DEFAULT_MESSAGE = "Not logged in."


class StorageError(DFSError):
    DEFAULT_MESSAGE = "Storage unavailable."
