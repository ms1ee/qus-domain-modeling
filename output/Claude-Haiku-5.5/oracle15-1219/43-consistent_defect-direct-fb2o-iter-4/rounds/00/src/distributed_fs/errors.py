"""Exception types shared by all modules."""


class FSError(Exception):
    """User-facing failure. The message is displayed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
