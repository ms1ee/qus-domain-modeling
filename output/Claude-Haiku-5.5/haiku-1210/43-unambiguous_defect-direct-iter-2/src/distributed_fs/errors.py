"""Exception types shared across the system."""


class FSError(Exception):
    """A user-facing failure. The message is shown to the user as-is."""


class LockBusyError(FSError):
    """A resource is locked by another process."""
