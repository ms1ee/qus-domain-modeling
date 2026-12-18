"""Exception types shared by the distributed file system modules."""


class FSError(Exception):
    """An error that is reported to the user (permission, not found, busy...)."""


class LockBusyError(FSError):
    """Raised when a file lock cannot be obtained within the wait period."""
