"""Application-wide exception hierarchy.

Each error category maps to one level of the multi-level error handling
required by the PRD so that the CLI can print a precise, user-friendly message.
"""


class SubwayError(Exception):
    """Base class for all errors raised by the subway fare system."""


class DataLoadError(SubwayError):
    """The subway data file is missing, unreadable or malformed."""


class DataUpdateError(SubwayError):
    """A data update operation (add line, modify station, update distance) failed."""


class InputFormatError(SubwayError):
    """The user query does not follow the 'Starting Station; Ending Station' format."""


class InvalidQueryError(SubwayError):
    """The query is syntactically valid but logically invalid (e.g. same start and end)."""


class StationNotFoundError(SubwayError):
    """A station name does not match any official Beijing Subway station."""


class RouteNotFoundError(SubwayError):
    """No path exists between the two stations under the current constraints."""


class PathCalculationError(SubwayError):
    """An unexpected problem occurred while computing the shortest path."""


class FareCalculationError(SubwayError):
    """An unexpected problem occurred while computing the fare."""
