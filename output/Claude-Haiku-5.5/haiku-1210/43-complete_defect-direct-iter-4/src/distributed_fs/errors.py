"""Exception types shared by the distributed file system modules."""


class FSError(Exception):
    """A user-facing error. ``message`` is printed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
