"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataError(SubwayError):
    """Raised when the subway dataset is missing, malformed, or inconsistent."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Starting Station; Ending Station' format."""

    DEFAULT_MESSAGE = (
        "Input format incorrect, please use 'Starting Station; Ending Station' format"
    )

    def __init__(self, message=None):
        super().__init__(message or self.DEFAULT_MESSAGE)


class StationNotFoundError(SubwayError):
    """Raised when a station name does not match any official station name."""

    def __init__(self, name, role=None, suggestions=None):
        self.name = name
        self.role = role
        self.suggestions = list(suggestions or [])
        label = f"{role} station" if role else "Station"
        message = (
            f"{label} '{name}' does not exist, please check the station name"
        )
        if self.suggestions:
            message += f" (did you mean: {', '.join(self.suggestions)}?)"
        super().__init__(message)


class InvalidQueryError(SubwayError):
    """Raised when a query is logically invalid (e.g. identical start and end stations)."""


class NoPathError(SubwayError):
    """Raised when no route can be found between two stations under the current settings."""


class FareCalculationError(SubwayError, ValueError):
    """Raised when a fare cannot be calculated for the given input.

    Derives from ValueError so that invalid numeric values are reported as
    the standard value error as well as a subway error.
    """
