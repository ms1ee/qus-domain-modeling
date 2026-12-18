"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataError(SubwayError):
    """Raised when subway network data is missing, malformed, or invalid."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name, role=None):
        self.name = name
        self.role = role
        if role:
            message = f"{role} station '{name}' does not exist, please check the station name"
        else:
            message = f"Station '{name}' does not exist, please check the station name"
        super().__init__(message)


class InputFormatError(SubwayError):
    """Raised when user input does not follow the 'Start; End' format."""

    def __init__(self, message=None):
        super().__init__(
            message
            or "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )


class InvalidQueryError(SubwayError):
    """Raised when a query is logically invalid (e.g. identical start and end)."""


class NoPathError(SubwayError):
    """Raised when no path can be found between two stations."""


class CalculationError(SubwayError):
    """Raised when path or fare calculation fails unexpectedly."""
