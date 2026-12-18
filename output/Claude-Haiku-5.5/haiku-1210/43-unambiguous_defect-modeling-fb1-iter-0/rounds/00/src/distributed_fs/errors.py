"""Error types shared by all modules."""


class FSError(Exception):
    """User-facing failure. The message is displayed verbatim."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
