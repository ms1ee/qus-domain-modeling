"""Domain exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all domain errors raised by the system."""


class DataError(SubwayError):
    """Raised when the subway dataset cannot be loaded, is malformed, or cannot be updated."""


class InputFormatError(SubwayError):
    """Raised when a user query does not follow the 'Starting Station; Ending Station' format."""

    DEFAULT_MESSAGE = (
        "Input format incorrect, please use 'Starting Station; Ending Station' format"
    )

    def __init__(self, message=None):
        super().__init__(message or self.DEFAULT_MESSAGE)


class UnknownStationError(SubwayError):
    """Raised when a station name does not match any official Beijing Subway station."""

    def __init__(self, role, name):
        self.role = role
        self.name = name
        super().__init__(
            f"{role} station '{name}' does not exist, please check the station name"
        )


class SameStationError(SubwayError):
    """Raised when the starting station and the ending station are identical."""

    def __init__(self):
        super().__init__("Starting station cannot be the same as the ending station")


class NoRouteError(SubwayError):
    """Raised when no path exists between two stations under the given constraints."""


class FareCalculationError(SubwayError):
    """Raised when the fare of a computed route cannot be determined."""
