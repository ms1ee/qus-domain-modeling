"""Error types shared by all modules."""


class FSError(Exception):
    """A user-facing error. ``message`` is printed as-is by the CLI."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class LockBusyError(FSError):
    """Raised when a file lock cannot be acquired."""
