"""Application-specific exception hierarchy for the Beijing Subway fare system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the expected input format."""


class StationNotFoundError(SubwayError):
    """Raised when a referenced station does not exist in the network."""


class SameStationError(SubwayError):
    """Raised when the starting and ending stations are identical."""


class PathNotFoundError(SubwayError):
    """Raised when no route satisfies the query constraints."""


class PathCalculationError(SubwayError):
    """Raised when an unexpected problem occurs during path computation."""


class FareCalculationError(SubwayError):
    """Raised when a fare cannot be computed for the given distance."""


class DataError(SubwayError):
    """Raised when the subway network data is malformed or inconsistent."""
