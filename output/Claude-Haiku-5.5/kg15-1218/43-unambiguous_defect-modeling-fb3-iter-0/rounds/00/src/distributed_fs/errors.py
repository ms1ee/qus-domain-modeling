"""Error types shared by all modules of the distributed file system."""


class DFSError(Exception):
    """Operation failure carrying a user-facing message and a status code."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

    def __str__(self):
        return self.message
