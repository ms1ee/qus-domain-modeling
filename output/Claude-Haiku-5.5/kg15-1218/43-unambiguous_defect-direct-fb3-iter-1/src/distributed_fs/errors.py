"""Error types used across the file system."""


class FSError(Exception):
    """A user-visible failure (permission denied, file not found, ...)."""
