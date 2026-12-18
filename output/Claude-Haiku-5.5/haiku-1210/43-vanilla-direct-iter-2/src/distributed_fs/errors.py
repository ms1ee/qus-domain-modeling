"""Exceptions shared by all modules."""


class FSError(Exception):
    """User-facing failure. The message is printed as-is to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
