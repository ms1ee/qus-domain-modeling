"""Exception hierarchy shared by all Beijing Subway fare system modules.

Validation-type errors also derive from ValueError so that callers using the
standard Python exception types can catch them.
"""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataLoadError(SubwayError):
    """Raised when the subway dataset file cannot be read or is malformed."""


class NetworkError(SubwayError, ValueError):
    """Raised when network data is invalid or an update cannot be applied."""


class StationNotFoundError(SubwayError, ValueError):
    """Raised when a station name does not match any official station."""


class InputFormatError(SubwayError, ValueError):
    """Raised when a user query does not follow the 'Start; End' format."""


class LogicalInputError(SubwayError, ValueError):
    """Raised when a user query is logically invalid (e.g. same start and end)."""


class PathfindingError(SubwayError, ValueError):
    """Raised when the path search cannot be configured or executed."""


class PathNotFoundError(PathfindingError):
    """Raised when no route exists between two stations under the constraints."""


class FareCalculationError(SubwayError, ValueError):
    """Raised when a fare or travel-time calculation fails."""
