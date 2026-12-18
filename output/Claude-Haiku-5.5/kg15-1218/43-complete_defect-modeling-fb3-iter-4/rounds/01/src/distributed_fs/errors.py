"""Error types shared by all modules."""


class FileSystemError(Exception):
    """A user-facing error carrying a status code and message."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

    def __str__(self):
        return self.message
