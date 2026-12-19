"""Exception types used across the file system."""


class FileSystemError(Exception):
    """Base class for all expected file system errors."""


class AuthenticationError(FileSystemError):
    """Login or session validation failed."""


class PermissionDeniedError(FileSystemError):
    """The current user may not perform the requested operation."""


class NotFoundError(FileSystemError):
    """A requested file does not exist."""


class ValidationError(FileSystemError):
    """Invalid user input."""


class BusyError(FileSystemError):
    """A resource is locked by another process."""


class LimitError(FileSystemError):
    """A system limit was reached."""


class StorageError(FileSystemError):
    """Storage server failure."""
