"""Exception hierarchy used throughout the subway fare system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataError(SubwayError):
    """Raised when the subway data file is missing or malformed."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the expected input format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be resolved to any known station."""

    def __init__(self, query, role="Starting"):
        self.query = query
        self.role = role
        super().__init__(
            f"{role} station '{query}' does not exist, please check the station name"
        )


class LogicError(SubwayError):
    """Raised for logically invalid requests (e.g. identical start and end)."""


class NoPathError(SubwayError):
    """Raised when no path can be found between two stations."""


class FareError(SubwayError):
    """Raised when a fare cannot be calculated for the given input."""
