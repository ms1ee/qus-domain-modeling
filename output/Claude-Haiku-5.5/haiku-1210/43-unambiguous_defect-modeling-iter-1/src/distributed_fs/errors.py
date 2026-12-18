"""Error types. str(exception) is always a user-facing message."""


class FSError(Exception):
    """Base class for all expected file system errors."""


class PermissionDenied(FSError):
    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileNotFound(FSError):
    def __init__(self, message="File not found."):
        super().__init__(message)


class FileBusy(FSError):
    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)


class AuthError(FSError):
    def __init__(self, message="Invalid username or password."):
        super().__init__(message)


class SessionError(FSError):
    def __init__(self, message="Not logged in. Please login first."):
        super().__init__(message)


class MaxClientsError(FSError):
    def __init__(self, message="Maximum number of clients reached."):
        super().__init__(message)


class ValidationError(FSError):
    def __init__(self, message="Invalid input."):
        super().__init__(message)
