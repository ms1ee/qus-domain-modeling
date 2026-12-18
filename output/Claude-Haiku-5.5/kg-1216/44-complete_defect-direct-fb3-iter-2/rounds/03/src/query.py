"""Query parsing, validation and execution for the CLI.

A query has the form "Starting Station; Ending Station".
"""

from models import StationNotFoundError
from pathfinding import ShortestPath
from report import build_summary


FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow the 'A; B' format."""


class StationError(QueryError):
    """A station name does not exist in the network."""


class LogicError(QueryError):
    """The query is logically invalid, e.g. identical start and end."""


class PathNotFoundError(QueryError):
    """No route exists under the current configuration."""


class CalculationError(QueryError):
    """Path or fare calculation failed unexpectedly."""


def parse_query(text):
    """Split a query into (starting station, ending station) strings.

    Accepts the ASCII semicolon and the full-width semicolon as separator.

    Raises:
        InputFormatError: when the separator count or the names are invalid.
    """
    if not isinstance(text, str) or not text.strip():
        raise InputFormatError(FORMAT_MESSAGE)
    normalized = text.strip().replace("\uff1b", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise InputFormatError(FORMAT_MESSAGE)
    start = " ".join(parts[0].split())
    end = " ".join(parts[1].split())
    if not start or not end:
        raise InputFormatError(FORMAT_MESSAGE)
    return start, end


def _resolve(network, name, role):
    try:
        return network.resolve_station(name)
    except StationNotFoundError as exc:
        message = f"{role} station '{name}' does not exist, please check the station name"
        if exc.suggestions:
            message += " (did you mean: " + ", ".join(exc.suggestions) + "?)"
        raise StationError(message) from None


def resolve_stations(network, start, end):
    """Standardise both station names and validate them.

    Returns:
        (start_name, end_name) using official station names.

    Raises:
        StationError, LogicError.
    """
    start_name = _resolve(network, start, "Starting")
    end_name = _resolve(network, end, "Ending")
    if start_name == end_name:
        raise LogicError("Starting station cannot be the same as the ending station")
    return start_name, end_name


def run_query(network, text, config):
    """Parse, validate and answer one query.

    Returns:
        A report.PathSummary for the computed route.

    Raises:
        QueryError subclasses for all user-facing failures.
    """
    start, end = parse_query(text)
    start_name, end_name = resolve_stations(network, start, end)
    source = network.number_of(start_name)
    target = network.number_of(end_name)

    try:
        search = ShortestPath(network.graph, source, config)
    except Exception as exc:
        raise CalculationError(f"path calculation failed: {exc}") from exc

    if not search.has_path_to(target):
        if config.max_transfers is not None:
            raise PathNotFoundError(
                f"no route from '{start_name}' to '{end_name}' within "
                f"{config.max_transfers} transfer(s)")
        raise PathNotFoundError(f"no route found from '{start_name}' to '{end_name}'")

    stations, edges = search.path_with_edges(target)
    try:
        return build_summary(network, stations, edges, config.mode,
                             search.get_transfer_count(target))
    except Exception as exc:
        raise CalculationError(f"fare or summary calculation failed: {exc}") from exc
