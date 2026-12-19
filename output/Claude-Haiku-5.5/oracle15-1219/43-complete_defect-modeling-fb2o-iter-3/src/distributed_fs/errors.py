"""Common exception type used across the file system."""


class FSError(Exception):
    """Error raised for user-visible failures. ``message`` is shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
