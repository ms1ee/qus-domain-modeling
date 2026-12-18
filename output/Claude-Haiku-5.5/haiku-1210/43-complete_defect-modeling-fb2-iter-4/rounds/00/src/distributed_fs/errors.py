"""Exception types used across the distributed file system."""


class FSError(Exception):
    """A user-facing error. The message is shown to the user as-is."""
