"""Error types shared by all modules."""

LOCK_BUSY_MESSAGE = "File is being written by another process. Please retry later."


class FSError(Exception):
    """An error that is reported to the user as a plain message."""
