"""Common exception type for the distributed file system."""


class FSError(Exception):
    """A user-facing error. The message is shown directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
