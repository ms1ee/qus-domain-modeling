"""Exception types used across the file system."""


class FSError(Exception):
    """Base error carrying a user-facing message."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class PermissionDenied(FSError):
    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileNotFound(FSError):
    def __init__(self, message="File not found."):
        super().__init__(message)


class FileBusy(FSError):
    def __init__(self, message="File is being written by another process, please retry later."):
        super().__init__(message)


class AuthError(FSError):
    def __init__(self, message="Invalid username or password."):
        super().__init__(message)


class MaxClientsError(FSError):
    def __init__(self, message="Maximum number of clients reached."):
        super().__init__(message)


class StorageError(FSError):
    def __init__(self, message="Storage error."):
        super().__init__(message)
