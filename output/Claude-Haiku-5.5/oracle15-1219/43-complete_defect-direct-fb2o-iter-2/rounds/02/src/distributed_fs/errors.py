"""Common error type. Messages of DFSError are shown to the user as they are."""


class DFSError(Exception):
    """User-facing error raised by the proxy, storage and client layers."""
