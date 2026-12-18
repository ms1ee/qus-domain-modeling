"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all domain errors raised by the system."""


class DataError(SubwayError):
    """Raised when subway data is malformed, inconsistent, or cannot be loaded."""


class UnknownStationError(SubwayError):
    """Raised when a station name cannot be matched against the network."""

    def __init__(self, name, suggestions=None):
        self.name = name
        self.suggestions = list(suggestions or [])
        super().__init__(f"Station '{name}' does not exist")


class UnknownLineError(SubwayError):
    """Raised when a subway line name cannot be matched against the network."""

    def __init__(self, name, suggestions=None):
        self.name = name
        self.suggestions = list(suggestions or [])
        super().__init__(f"Line '{name}' does not exist")


class InvalidQueryError(SubwayError):
    """Raised when user input or query options fail validation."""


class PathNotFoundError(SubwayError):
    """Raised when no route satisfying the query constraints exists."""


class FareCalculationError(SubwayError):
    """Raised when a fare cannot be calculated for the given distance."""
