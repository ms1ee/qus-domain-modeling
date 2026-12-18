"""Application-level error type shown to the user."""


class FSError(Exception):
    """Error whose message is meant to be displayed to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message

    def __str__(self):
        return self.message
