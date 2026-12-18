"""Input parsing and validation for CLI queries."""

import difflib
import re

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
_SEPARATOR_PATTERN = re.compile(r"[;；]")


class ValidationError(Exception):
    """Base class for user input validation errors."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class InputFormatError(ValidationError):
    """The query string does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(ValidationError):
    """A station name does not exist in the network."""


class LogicValidationError(ValidationError):
    """The query is logically invalid (e.g. identical start and end)."""


def normalize_text(text):
    """Collapse whitespace (including full-width spaces) and strip the text."""
    return " ".join(str(text).replace("\u3000", " ").split())


def parse_query(text):
    """Split a query string into raw starting and ending station names.

    Accepts ASCII ';' or full-width '；' as separator.

    Returns:
        tuple: ``(start_raw, end_raw)``.

    Raises:
        InputFormatError: If the format is wrong.
    """
    if text is None:
        raise InputFormatError(FORMAT_MESSAGE)
    parts = _SEPARATOR_PATTERN.split(str(text))
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start, end = normalize_text(parts[0]), normalize_text(parts[1])
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


def standardize_station_name(raw_name, network, role="Starting"):
    """Map user input to the official station name.

    Matching order: exact name, case-insensitive name, and name with or
    without the '站' suffix. Unknown names raise with close-match suggestions.

    Args:
        raw_name: Name typed by the user.
        network: ``SubwayNetwork`` instance.
        role: "Starting" or "Ending", used in error messages.

    Returns:
        str: The official station name.

    Raises:
        StationNotFoundError: If no station matches.
    """
    name = normalize_text(raw_name)
    if not name:
        raise InputFormatError(FORMAT_MESSAGE)

    if network.has_station(name):
        return name

    folded = {station.casefold(): station for station in network.station_to_number}
    if name.casefold() in folded:
        return folded[name.casefold()]

    variants = [name + "站"]
    if name.endswith("站"):
        variants.append(name[:-1])
    for variant in variants:
        if network.has_station(variant):
            return variant
        if variant.casefold() in folded:
            return folded[variant.casefold()]

    suggestions = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.6)
    message = f"{role} station '{name}' does not exist, please check the station name"
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    raise StationNotFoundError(message)


def validate_query(network, start_raw, end_raw):
    """Validate and standardise both station names of a query.

    Returns:
        tuple: ``(start, end)`` official station names.

    Raises:
        StationNotFoundError: If a station does not exist.
        LogicValidationError: If start and end are the same station.
    """
    start = standardize_station_name(start_raw, network, role="Starting")
    end = standardize_station_name(end_raw, network, role="Ending")
    if start == end:
        raise LogicValidationError("Starting station cannot be the same as the ending station")
    return start, end
