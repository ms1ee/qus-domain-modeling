"""Exception types shared across the system."""


class FSError(Exception):
    """A user-facing error. The message is meant to be displayed directly."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class LockBusyError(FSError):
    """Raised when a lock cannot be acquired."""
