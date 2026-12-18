"""Common exception type for user-facing errors."""


class DFSError(Exception):
    """Raised for errors whose message should be shown to the user."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message
