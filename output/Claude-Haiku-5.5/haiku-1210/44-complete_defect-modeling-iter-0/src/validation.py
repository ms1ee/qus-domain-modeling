"""User-input validation for CLI queries.

Handles format checks ("Starting Station; Ending Station"), station name
standardisation against the official network, and logical checks.
"""

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query string does not follow the expected format."""


class StationNotFoundError(ValueError):
    """Raised when a station name does not match any official station."""


class LogicalValidationError(ValueError):
    """Raised when a query is logically invalid (e.g. same start and end)."""


def parse_query(text):
    """Split a query string into raw start and end station names.

    Args:
        text: Input such as ``"Station A; Station B"``. Full-width semicolons
            are accepted as well.

    Returns:
        tuple: ``(start_raw, end_raw)`` with surrounding whitespace removed.

    Raises:
        InputFormatError: If the separator count or emptiness is wrong.
    """
    normalized = text.replace("\uff1b", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def _normalize_key(name):
    """Build a comparison key: no whitespace, lower case, no trailing '站'."""
    key = "".join(name.split()).lower()
    if key.endswith("站"):
        key = key[:-1]
    return key


def resolve_station(graph, raw_name, label):
    """Map a user-typed station name to the official station name.

    Exact matches are preferred. Otherwise a match ignoring case, whitespace
    and a trailing '站' is accepted if it is unambiguous.

    Args:
        graph: The ``Graph`` containing official station names.
        raw_name: Name typed by the user.
        label: "Starting" or "Ending", used in error messages.

    Returns:
        str: The official station name.

    Raises:
        StationNotFoundError: If no unique station matches.
    """
    name = raw_name.strip()
    if graph.has_station(name):
        return name
    key = _normalize_key(name)
    matches = [s for s in graph.station_to_number if _normalize_key(s) == key]
    if len(matches) == 1:
        return matches[0]
    raise StationNotFoundError(
        f"{label} station '{raw_name}' does not exist, please check the station name"
    )


def validate_query(graph, text):
    """Validate a full query string and return official station names.

    Args:
        graph: The ``Graph`` of the network.
        text: Raw user input.

    Returns:
        tuple: ``(start_station, end_station)`` official names.

    Raises:
        InputFormatError, StationNotFoundError, LogicalValidationError
    """
    start_raw, end_raw = parse_query(text)
    start = resolve_station(graph, start_raw, "Starting")
    end = resolve_station(graph, end_raw, "Ending")
    if start == end:
        raise LogicalValidationError("Starting station cannot be the same as the ending station")
    return start, end
