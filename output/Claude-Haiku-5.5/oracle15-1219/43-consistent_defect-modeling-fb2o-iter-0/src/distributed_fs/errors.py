"""Exception types used across the package."""


class FileSystemError(Exception):
    """An expected error whose message is displayed to the user."""


class LockBusyError(FileSystemError):
    """Raised when a lock is held by another process."""
