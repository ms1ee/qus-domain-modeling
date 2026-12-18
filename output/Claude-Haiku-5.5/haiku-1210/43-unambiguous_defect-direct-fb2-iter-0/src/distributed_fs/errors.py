"""Error types used across the file system."""


class FSError(Exception):
    """User-facing failure. The message is shown to the user as is."""


class FileBusyError(FSError):
    """Raised when a lock cannot be acquired because another process holds it."""
