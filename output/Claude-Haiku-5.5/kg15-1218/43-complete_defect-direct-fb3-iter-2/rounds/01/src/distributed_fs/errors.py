"""Exception types used across the distributed file system.

Messages of these exceptions are shown to the user as-is.
"""


class FSError(Exception):
    """A user-facing error raised by the file system components."""


class StorageError(FSError):
    """Raised when storage servers cannot satisfy a request."""
