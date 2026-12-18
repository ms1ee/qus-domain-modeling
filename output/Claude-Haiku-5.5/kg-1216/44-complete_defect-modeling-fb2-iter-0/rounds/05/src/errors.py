"""Domain-specific exception hierarchy for the Beijing Subway fare system.

All errors that are expected during normal operation derive from
``SubwayError`` so that the command-line layer can catch them in one place
and display a friendly message instead of crashing.
"""


class SubwayError(Exception):
    """Base class for all expected errors raised by the subway system."""


class DataError(SubwayError):
    """Raised when subway network data is missing, malformed or inconsistent."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Start; End' format."""


class StationNotFoundError(SubwayError):
    """Raised when a station name does not match any official station."""

    def __init__(self, station_name, role="Station"):
        self.station_name = station_name
        self.role = role
        super().__init__(
            f"{role} station '{station_name}' does not exist, "
            f"please check the station name"
        )


class SameStationError(SubwayError):
    """Raised when the starting station equals the ending station."""

    def __init__(self):
        super().__init__("Starting station cannot be the same as the ending station")


class NoRouteError(SubwayError):
    """Raised when no path can be found between two stations."""


class FareCalculationError(SubwayError, ValueError):
    """Raised when a fare or travel-time calculation receives invalid input.

    It is also a ``ValueError`` so that callers validating numeric arguments
    with the standard exception type handle it naturally.
    """


class InvalidDistanceTypeError(FareCalculationError, TypeError):
    """Raised when a distance argument is not a real number.

    It is both a ``FareCalculationError`` and a ``TypeError``.
    """
