"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all domain errors raised by this package."""


class DataError(SubwayError):
    """Raised when the subway data file is missing, unreadable or malformed."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name, role=None):
        self.name = name
        self.role = role
        prefix = f"{role} station" if role else "Station"
        super().__init__(f"{prefix} '{name}' does not exist, please check the station name")


class InvalidQueryError(SubwayError):
    """Raised when a syntactically valid query is logically invalid (e.g. same start and end)."""


class NoRouteError(SubwayError):
    """Raised when no path satisfying the query constraints can be found."""


class FareCalculationError(SubwayError):
    """Raised when the fare for a computed route cannot be calculated."""
