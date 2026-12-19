"""Error types shared across the system."""


class FSError(Exception):
    """A user-facing error. `message` is printed to the user."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
