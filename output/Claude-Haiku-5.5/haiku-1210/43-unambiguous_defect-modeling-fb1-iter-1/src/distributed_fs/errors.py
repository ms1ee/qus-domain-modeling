"""Exception types shared by all modules. Messages are shown to the user."""


class FSError(Exception):
    """Base error. status_code mirrors the OperationResponse status codes."""

    status_code = 400

    def __init__(self, message="Operation failed."):
        super().__init__(message)
        self.message = message


class ValidationError(FSError):
    status_code = 400


class AuthenticationError(FSError):
    status_code = 401

    def __init__(self, message="Invalid username or password."):
        super().__init__(message)


class SessionError(FSError):
    status_code = 401

    def __init__(self, message="Not logged in or session expired. Please login first."):
        super().__init__(message)


class PermissionDenied(FSError):
    status_code = 403

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileMissing(FSError):
    status_code = 404

    def __init__(self, message="File not found."):
        super().__init__(message)


class FileBusy(FSError):
    status_code = 423

    def __init__(self, message="File is being written by another process. Please retry later."):
        super().__init__(message)


class CapacityError(FSError):
    status_code = 503

    def __init__(self, message="Maximum number of clients reached."):
        super().__init__(message)


class StorageError(FSError):
    status_code = 500

    def __init__(self, message="Storage error."):
        super().__init__(message)
