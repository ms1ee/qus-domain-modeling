"""Exception types shared across the system.

Every exception derives from DFSError; its message is what the user sees.
"""


class DFSError(Exception):
    """Base class for user-visible errors."""


class AuthError(DFSError):
    """Authentication or login-state error."""


class PermissionDeniedError(DFSError):
    """Raised when the access-control check fails."""


class NotFoundError(DFSError):
    """Raised when a file cannot be resolved."""


class AlreadyExistsError(DFSError):
    """Raised when creating a file that already exists."""


class BusyError(DFSError):
    """Raised when a file is locked by another process."""


class MaxClientsError(DFSError):
    """Raised when the maximum number of client processes is reached."""


class InvalidArgumentError(DFSError):
    """Raised for invalid names, permission levels or sizes."""


class StorageError(DFSError):
    """Raised when a storage server operation fails."""
