"""Error types used across the file system."""


class FSError(Exception):
    """User-facing failure; its message is displayed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
