"""Common error type used across the system."""


class FSError(Exception):
    """An error whose message is shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
