"""Exception types shared by all modules."""


class FSError(Exception):
    """User-visible failure. ``message`` holds the text shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class LockBusy(FSError):
    """Raised when a non-blocking lock is held by another process."""
