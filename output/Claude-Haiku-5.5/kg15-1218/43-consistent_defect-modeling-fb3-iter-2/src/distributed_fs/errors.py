"""Exception types used across the file system."""


class FSError(Exception):
    """A user-facing error. ``str(exc)`` is the message shown to the user."""


class LockBusyError(FSError):
    """Raised when a lock file is held by another process."""
