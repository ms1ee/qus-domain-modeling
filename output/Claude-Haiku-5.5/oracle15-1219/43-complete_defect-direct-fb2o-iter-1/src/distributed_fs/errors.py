"""Exception types used across the distributed file system."""


class DFSError(Exception):
    """An error that is reported to the user with a readable message."""


class ResourceBusyError(DFSError):
    """A lock could not be acquired within the allowed time."""


class FileBusyError(DFSError):
    """A file is currently being written by another process."""
