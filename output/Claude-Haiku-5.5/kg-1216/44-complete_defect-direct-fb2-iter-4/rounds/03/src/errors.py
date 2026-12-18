"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataError(SubwayError):
    """Raised when subway network data is missing, malformed, or inconsistent."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Start; End' format."""


class QueryLogicError(SubwayError):
    """Raised when a query is logically invalid (e.g. identical start and end)."""


class StationNotFoundError(SubwayError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name, role="Starting"):
        self.name = name
        self.role = role
        super().__init__(
            f"{role} station '{name}' does not exist, please check the station name"
        )


class PathNotFoundError(SubwayError):
    """Raised when no route can be found between two stations."""


class FareCalculationError(SubwayError, ValueError):
    """Raised when a fare or travel time cannot be calculated from the given input.

    Also a ValueError so that invalid numeric values (e.g. negative distances)
    are catchable with the standard exception type.
    """


class FareTypeError(FareCalculationError, TypeError):
    """Raised when a fare calculation receives a value of the wrong type."""
