"""Common exception types used across the distributed file system."""


class FSError(Exception):
    """A user-facing error. The message is shown to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message

    def __str__(self):
        return self.message
