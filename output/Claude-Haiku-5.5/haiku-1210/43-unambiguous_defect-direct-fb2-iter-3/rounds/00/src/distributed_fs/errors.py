"""Common exception type for user-visible errors."""


class FSError(Exception):
    """An error whose message is shown to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message

    def __str__(self):
        return self.message
