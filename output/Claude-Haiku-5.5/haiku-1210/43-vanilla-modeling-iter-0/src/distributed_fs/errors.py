"""Exception types shared by all tiers of the file system."""


class DFSError(Exception):
    """A user-visible failure. str(exc) is the message shown to the user."""
