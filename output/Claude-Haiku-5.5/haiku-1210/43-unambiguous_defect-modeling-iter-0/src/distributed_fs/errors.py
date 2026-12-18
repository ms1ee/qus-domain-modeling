"""Exception types shared by all modules."""


class ProxyError(Exception):
    """Error raised by the proxy/client layers. Carries a user-facing message."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
