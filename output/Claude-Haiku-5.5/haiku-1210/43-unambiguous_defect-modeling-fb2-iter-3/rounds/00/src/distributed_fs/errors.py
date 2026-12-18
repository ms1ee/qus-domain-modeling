"""Error types used across the system."""


class DFSError(Exception):
    """A user-facing error. ``message`` is displayed directly to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
