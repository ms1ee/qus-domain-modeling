"""Shared error type."""


class ProxyError(Exception):
    """A request could not be fulfilled. Carries a user-facing message and a status code."""

    def __init__(self, message, code=400):
        super().__init__(message)
        self.message = message
        self.code = code
