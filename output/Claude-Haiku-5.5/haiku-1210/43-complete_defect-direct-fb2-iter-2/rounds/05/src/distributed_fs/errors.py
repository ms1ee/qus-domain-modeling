"""Common error type used across the file system."""


class FSError(Exception):
    """Error raised for any user-visible failure."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
