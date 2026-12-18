"""Application-level error type carrying a user-facing message."""


class FSError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message
