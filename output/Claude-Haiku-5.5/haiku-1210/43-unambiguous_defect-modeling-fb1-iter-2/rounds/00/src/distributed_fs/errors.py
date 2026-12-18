"""Exception types used across the distributed file system."""


class FSError(Exception):
    """A user-facing error. The message is printed to the user as-is."""


class LockBusyError(FSError):
    """Raised when a resource lock cannot be acquired within the wait limit."""
