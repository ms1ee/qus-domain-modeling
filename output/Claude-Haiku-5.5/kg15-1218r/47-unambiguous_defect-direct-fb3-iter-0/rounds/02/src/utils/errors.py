"""Helpers for turning low-level exceptions into safe, friendly messages."""


def friendly_file_error(exc):
    """Describe a file-system exception without leaking system details."""
    if isinstance(exc, FileNotFoundError):
        return "file or folder not found."
    if isinstance(exc, PermissionError):
        return "permission denied."
    return "a file system error occurred."
