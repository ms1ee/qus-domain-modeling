"""Error types shared by all modules."""


class FSError(Exception):
    """An error that is reported to the user as a readable message."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
