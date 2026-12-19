"""Error types reported to the user as plain messages."""


class FSError(Exception):
    """An error whose message is shown to the user as-is."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class MaxClientsError(FSError):
    """Raised when the maximum number of concurrent clients is reached."""


class StorageUnavailableError(FSError):
    """Raised when no storage server can serve a request."""
