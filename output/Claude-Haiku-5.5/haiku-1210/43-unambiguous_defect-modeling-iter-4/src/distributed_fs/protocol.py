"""Shared error type and response conventions."""


class FSError(Exception):
    """Raised when a file system operation fails. The message is shown to the user."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

    def __str__(self):
        return self.message
