"""Shared exception type used for user-facing errors."""


class FSError(Exception):
    """Error that carries a message suitable for displaying to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
