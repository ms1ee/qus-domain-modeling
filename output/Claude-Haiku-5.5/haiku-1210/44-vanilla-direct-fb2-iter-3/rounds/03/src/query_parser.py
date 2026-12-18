"""Input parsing and station name standardisation for CLI queries."""

from __future__ import annotations

import re
from typing import Tuple

try:  # when imported as part of the ``src`` package
    from .models import SubwayNetwork
except ImportError:  # when the src/ directory itself is on sys.path
    from models import SubwayNetwork

FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """The query text does not follow the 'Start; End' format."""


class StationNotFoundError(LookupError):
    """A station name does not exist in the network."""


class LogicalQueryError(ValueError):
    """The query is logically invalid (e.g. same start and end)."""


def parse_query(text: str) -> Tuple[str, str]:
    """Split a query of the form ``Starting Station; Ending Station``.

    Both the ASCII semicolon and the full-width semicolon are accepted.

    Raises:
        InputFormatError: If the format is wrong or a station part is empty.
    """
    if text is None or not text.strip():
        raise InputFormatError(FORMAT_MESSAGE)
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


def _normalize(name: str) -> str:
    """Normalise a name for lenient matching (case, spaces, trailing '站')."""
    text = re.sub(r"[\s_\-]+", "", name).casefold()
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def standardize_station_name(network: SubwayNetwork, raw: str, role: str) -> str:
    """Map user input to the official station name.

    Args:
        network: The subway network.
        raw: The name typed by the user.
        role: ``"Starting"`` or ``"Ending"`` (used in error messages).

    Raises:
        StationNotFoundError: If no station matches.
    """
    name = raw.strip()
    if network.has_station(name):
        return name
    index = {_normalize(s): s for s in network.station_names()}
    key = _normalize(name)
    if key in index:
        return index[key]
    raise StationNotFoundError(
        f"{role} station '{raw.strip()}' does not exist, please check the station name")


def validate_logic(start: str, end: str) -> None:
    """Raise :class:`LogicalQueryError` if the start and end are identical."""
    if start == end:
        raise LogicalQueryError(
            "Starting station cannot be the same as the ending station")
