"""Shared exception type for user-facing failures."""


class DFSError(Exception):
    """Raised for failures that should be reported to the user as a message."""
