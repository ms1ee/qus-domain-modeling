"""Error types shared by all modules."""


class FSError(Exception):
    """A user-facing error. The message is printed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class LockBusy(FSError):
    """Raised when a lock is held by another process."""

    def __init__(self, message="Resource is locked by another process. Please retry later."):
        super().__init__(message)
