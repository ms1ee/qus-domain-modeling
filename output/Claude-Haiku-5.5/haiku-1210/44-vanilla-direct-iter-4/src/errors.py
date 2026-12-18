"""Custom exception hierarchy for the Beijing Subway fare calculation system."""


class SubwayError(Exception):
    """Base class for all application-specific errors."""


class DataLoadError(SubwayError):
    """Raised when the subway data file cannot be read or is malformed."""


class DataUpdateError(SubwayError):
    """Raised when a data update request (add line, modify station, ...) is invalid."""


class InputFormatError(SubwayError):
    """Raised when user input does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(SubwayError):
    """Raised when a referenced station does not exist in the network."""


class LogicalInputError(SubwayError):
    """Raised when user input is syntactically valid but logically invalid."""


class PathCalculationError(SubwayError):
    """Raised when the path calculation fails unexpectedly."""


class PathNotFoundError(SubwayError):
    """Raised when no route exists between two stations (e.g. transfer limit too strict)."""


class FareCalculationError(SubwayError):
    """Raised when a fare cannot be calculated for the given input."""
