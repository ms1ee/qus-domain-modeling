"""Exception hierarchy used across the file system."""


class FSError(Exception):
    """Base error. ``code`` is used as the response status code."""

    code = 400

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class AuthError(FSError):
    code = 401


class SessionError(FSError):
    code = 401


class PermissionDenied(FSError):
    code = 403

    def __init__(self, message="Permission denied."):
        super().__init__(message)


class NotFoundError(FSError):
    code = 404


class BusyError(FSError):
    code = 423


class MaxClientsError(FSError):
    code = 503


class StorageError(FSError):
    code = 500
