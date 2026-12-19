"""Exception types shared across the distributed file system."""


class FSError(Exception):
    """A user-visible error. The message is printed as-is by the shell."""
