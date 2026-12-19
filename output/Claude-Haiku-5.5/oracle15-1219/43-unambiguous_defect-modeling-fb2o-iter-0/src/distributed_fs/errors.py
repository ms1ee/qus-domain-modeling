"""Exception types shared by all modules."""


class ProxyError(Exception):
    """An error whose message is shown to the user."""


class LockBusyError(ProxyError):
    """A resource is locked by another process."""

    def __init__(self, message=None):
        super().__init__(message or "File is being written by another process, please retry later.")
