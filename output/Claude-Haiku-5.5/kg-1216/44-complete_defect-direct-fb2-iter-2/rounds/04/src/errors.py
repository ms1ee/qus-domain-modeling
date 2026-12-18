"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all domain errors raised by the subway fare system."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be matched to an official station."""


class PathNotFoundError(SubwayError):
    """Raised when no route satisfies the query constraints."""


class DataError(SubwayError):
    """Raised when network data is invalid or an data update cannot be applied."""


class FareCalculationError(SubwayError, ValueError):
    """Raised when a fare cannot be calculated from the given distance.

    Also derives from ValueError so that invalid numeric input is reported
    as a standard value error as well.
    """
