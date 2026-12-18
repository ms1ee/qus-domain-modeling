"""Error types used across the distributed file system."""


class FSError(Exception):
    """A user-visible failure (permission denied, file not found, busy, ...)."""
