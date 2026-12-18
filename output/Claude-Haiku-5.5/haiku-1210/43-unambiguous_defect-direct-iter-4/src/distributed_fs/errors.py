"""Error types shared by all modules of the distributed file system."""


class FSError(Exception):
    """A user-facing error. Its message is shown to the user unchanged."""
