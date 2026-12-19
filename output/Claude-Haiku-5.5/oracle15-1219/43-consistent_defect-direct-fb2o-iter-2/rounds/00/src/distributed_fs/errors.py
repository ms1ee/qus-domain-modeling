"""Common exception type used across the distributed file system."""


class FSError(Exception):
    """A user-facing error. Its message is printed directly to the user."""
