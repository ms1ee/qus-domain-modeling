"""Exception types shared by the distributed file system modules."""


class FSError(Exception):
    """A user-facing error. The message is printed as-is."""
