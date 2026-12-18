"""Exception hierarchy. Each error carries an HTTP-like status code."""


class FSError(Exception):
    status_code = 400

    def __init__(self, message="Error."):
        super().__init__(message)
        self.message = message

    def __str__(self):
        return self.message


class AuthError(FSError):
    status_code = 401

    def __init__(self, message="Please login first."):
        super().__init__(message)


class PermissionDenied(FSError):
    status_code = 403

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class FileMissingError(FSError):
    status_code = 404

    def __init__(self, message="File not found."):
        super().__init__(message)


class FileBusyError(FSError):
    status_code = 423

    def __init__(
        self,
        message="File is being written by another process, please retry later.",
    ):
        super().__init__(message)


class LimitError(FSError):
    status_code = 429

    def __init__(self, message="Maximum number of clients reached."):
        super().__init__(message)


class ValidationError(FSError):
    status_code = 400


class StorageUnavailableError(FSError):
    status_code = 503

    def __init__(self, message="No storage server is available."):
        super().__init__(message)
