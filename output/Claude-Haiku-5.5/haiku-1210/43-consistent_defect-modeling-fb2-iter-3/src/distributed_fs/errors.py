"""Exception types used across the file system."""


class FSError(Exception):
    """Business-level error carrying a status code and a user-facing message."""

    def __init__(self, message, status_code=1):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
