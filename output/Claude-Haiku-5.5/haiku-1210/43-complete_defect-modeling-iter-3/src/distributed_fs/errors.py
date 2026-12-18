"""Exception types used across the file system."""


class FSError(Exception):
    """User-facing failure carrying a status code and a message."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
