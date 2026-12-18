"""Common exception type. Messages are user-facing."""


class DFSError(Exception):
    """An expected, user-visible error (permission denied, file not found, ...)."""
