"""Query orchestration: input parsing, station validation, path search and fare.

This module ties together the network, the path search and the fare
calculator, and returns a QueryResult that the report module formats.
"""

import difflib
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import ShortestPath

FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)


class QueryError(Exception):
    """Base class for all query-related errors."""


class InvalidQueryError(QueryError):
    """The user input is malformed or logically invalid."""


class PathNotFoundError(QueryError):
    """No route satisfies the query."""


class CalculationError(QueryError):
    """Path or fare calculation failed unexpectedly."""


@dataclass
class QueryResult:
    """Structured result of a single fare query.

    Attributes:
        start, end: official station names.
        mode: path query mode used.
        max_transfers: transfer limit used (or None).
        line_preference: list of preferred lines (empty if none).
        stations: ordered station names of the route.
        distance_m: total distance in meters.
        transfers: number of transfers.
        fare: fare in yuan.
        estimated_time_min: estimated travel time in minutes.
        segments: list of dicts with line, from, to and stations.
        transfer_points: list of dicts with station, from_line, to_line.
        lines: ordered list of distinct lines used.
    """

    start: str
    end: str
    mode: str
    max_transfers: object
    line_preference: list
    stations: list
    distance_m: int
    transfers: int
    fare: int
    estimated_time_min: float
    segments: list = field(default_factory=list)
    transfer_points: list = field(default_factory=list)
    lines: list = field(default_factory=list)


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Both ';' and the full-width '；' are accepted as separators.

    Raises:
        InvalidQueryError: if the format is incorrect.
    """
    if not isinstance(text, str):
        raise InvalidQueryError(FORMAT_ERROR_MESSAGE)
    normalized = text.strip().replace("；", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise InvalidQueryError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InvalidQueryError(FORMAT_ERROR_MESSAGE)
    return start, end


def resolve_station(network, text, role):
    """Standardise a station name and verify it exists.

    Args:
        network: SubwayNetwork.
        text: user-provided station name.
        role: "Starting" or "Ending", used in error messages.

    Returns:
        the official station name.

    Raises:
        InvalidQueryError: if the station does not exist.
    """
    official = network.standardize_station_name(text)
    if official is None:
        message = f"{role} station '{text}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(text.strip(), network.station_names(), n=3, cutoff=0.6)
        if suggestions:
            message += f" (did you mean: {', '.join(suggestions)}?)"
        raise InvalidQueryError(message)
    return official


def build_segments(stations, edges):
    """Group consecutive edges on the same line into route segments.

    Args:
        stations: station names along the route (len = len(edges) + 1).
        edges: Edge objects along the route.

    Returns:
        list of dicts: {"line", "from", "to", "stations"}.
    """
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    start_index = 0
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(_make_segment(stations, current_line, start_index, i))
            current_line = edge.line
            start_index = i
    segments.append(_make_segment(stations, current_line, start_index, len(edges)))
    return segments


def _make_segment(stations, line, a, b):
    return {
        "line": line,
        "from": stations[a],
        "to": stations[b],
        "stations": stations[a:b + 1],
    }


def _transfer_points(stations, edges):
    """Identify stations where the travelling line changes."""
    points = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            points.append({
                "station": stations[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return points


def _unique_lines(edges):
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    return lines


def run_query(network, start_text, end_text, config):
    """Answer a fare query.

    Args:
        network: SubwayNetwork.
        start_text, end_text: raw station names from the user.
        config: PathfindingConfig.

    Returns:
        QueryResult.

    Raises:
        InvalidQueryError, PathNotFoundError, CalculationError.
    """
    start = resolve_station(network, start_text, "Starting")
    end = resolve_station(network, end_text, "Ending")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")

    try:
        source_number = network.get_station_number(start)
        target_number = network.get_station_number(end)
        search = ShortestPath(network.graph, source_number, config)
        if not search.has_path_to(target_number):
            if config.max_transfers is not None:
                message = (
                    f"No route found from '{start}' to '{end}' within "
                    f"{config.max_transfers} transfer(s)"
                )
            else:
                message = f"No route found between '{start}' and '{end}'"
            raise PathNotFoundError(message)
        nodes, edges = search.path_with_edges(target_number)
        transfers = search.get_transfer_count(target_number)
    except QueryError:
        raise
    except Exception as exc:
        raise CalculationError(f"path calculation failed: {exc}") from exc

    distance = sum(edge.distance for edge in edges)
    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfers)
    except (TypeError, ValueError) as exc:
        raise CalculationError(f"fare calculation failed: {exc}") from exc

    stations = [network.get_station_name(n) for n in nodes]
    return QueryResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=stations,
        distance_m=distance,
        transfers=transfers,
        fare=fare,
        estimated_time_min=estimated_time,
        segments=build_segments(stations, edges),
        transfer_points=_transfer_points(stations, edges),
        lines=_unique_lines(edges),
    )
