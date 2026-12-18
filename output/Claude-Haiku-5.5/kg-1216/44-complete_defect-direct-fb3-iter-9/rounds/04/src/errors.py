"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Starting Station; Ending Station' format."""

    DEFAULT_MESSAGE = (
        "Input format incorrect, please use 'Starting Station; Ending Station' format"
    )

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.DEFAULT_MESSAGE)


class StationNotFoundError(SubwayError):
    """Raised when a station name does not match any official station."""

    def __init__(self, role: str, name: str) -> None:
        self.role = role
        self.name = name
        super().__init__(
            f"{role} station '{name}' does not exist, please check the station name"
        )


class SameStationError(SubwayError):
    """Raised when the starting station and the ending station are identical."""

    def __init__(self) -> None:
        super().__init__("Starting station cannot be the same as the ending station")


class NoPathError(SubwayError):
    """Raised when no route satisfies the query constraints between two stations."""


class PathCalculationError(SubwayError):
    """Raised when the shortest-path computation fails unexpectedly."""


class FareCalculationError(SubwayError):
    """Raised when the fare cannot be calculated for a route."""
