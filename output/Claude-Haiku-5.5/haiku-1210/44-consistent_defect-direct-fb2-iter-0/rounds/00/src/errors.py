"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all application-level errors."""


class DataError(SubwayError):
    """Raised when subway network data is malformed or an update is invalid."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Start; End' format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any known station."""


class LogicValidationError(SubwayError):
    """Raised when a query is logically invalid (e.g. start equals end)."""


class NoPathError(SubwayError):
    """Raised when no route satisfies the requested constraints."""
