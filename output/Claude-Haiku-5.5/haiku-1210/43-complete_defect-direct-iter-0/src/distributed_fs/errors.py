"""Exception types shared across the distributed file system."""


class DFSError(Exception):
    """Expected, user-facing error. The message is shown to the user as-is."""
