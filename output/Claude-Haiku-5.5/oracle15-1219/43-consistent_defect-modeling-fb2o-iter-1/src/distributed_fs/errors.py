"""User-facing error type used across the file system."""


class FSError(Exception):
    """Raised for failures that should be reported to the user as a message."""
