"""Exception types used across the file system."""


class FSError(Exception):
    """User-facing error; the message is displayed directly."""


class LockBusyError(FSError):
    """Raised when a file lock cannot be obtained in time."""
