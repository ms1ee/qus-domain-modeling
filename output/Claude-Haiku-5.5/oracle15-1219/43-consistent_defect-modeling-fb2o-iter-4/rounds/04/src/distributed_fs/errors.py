"""Exception types shared by all modules of the file system."""


class FSError(Exception):
    """A user-facing error. The message is displayed to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class UsageError(Exception):
    """Raised when a command is called with wrong arguments."""

    def __init__(self, usage):
        super().__init__(usage)
        self.usage = usage
