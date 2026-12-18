"""Error types shared by the distributed file system modules."""


class FSError(Exception):
    """User-visible failure. The message is printed as-is by the CLI."""


class LockBusyError(FSError):
    """Raised when a resource lock cannot be acquired."""
