"""Query orchestration: input parsing, validation, route computation and fare."""

import re
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath

INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)

# Accepted separators between the two station names.
_SEPARATOR_RE = re.compile(r"[;\uff1b,\uff0c]")


class QueryError(Exception):
    """Base class for all user-facing query errors."""


class InputFormatError(QueryError):
    """The query text is not in 'Starting Station; Ending Station' format."""


class StationNotFoundError(QueryError):
    """A station name does not exist in the network."""


class InvalidQueryError(QueryError):
    """The query is logically invalid (e.g. identical start and end stations)."""


class RouteNotFoundError(QueryError):
    """No route exists under the given constraints."""


class PathCalculationError(QueryError):
    """An unexpected failure occurred while computing the path."""


class FareCalculationError(QueryError):
    """An unexpected failure occurred while computing the fare."""


@dataclass
class Segment:
    """A contiguous ride on one line."""

    line: str
    start: str
    end: str
    station_names: list = field(default_factory=list)
    distance_m: int = 0


@dataclass
class TransferPoint:
    """A station where the passenger changes line."""

    station: str
    from_line: str
    to_line: str
    station_lines: list = field(default_factory=list)


@dataclass
class RouteResult:
    """Complete result of a fare/route query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list
    station_names: list
    distance_m: int
    transfer_count: int
    fare: int
    estimated_time_min: float
    lines: list
    segments: list
    transfer_points: list


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two raw station names.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = _SEPARATOR_RE.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_station_pair(network, start_raw, end_raw):
    """Standardize and validate a pair of station names.

    Returns:
        tuple: (official starting station name, official ending station name)

    Raises:
        StationNotFoundError, InvalidQueryError
    """
    start = network.standardize_station_name(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw.strip()}' does not exist, "
            "please check the station name"
        )
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw.strip()}' does not exist, "
            "please check the station name"
        )
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")
    return start, end


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    for i, edge in enumerate(edges):
        a, b = names[i], names[i + 1]
        if segments and segments[-1].line == edge.line:
            seg = segments[-1]
            seg.end = b
            seg.station_names.append(b)
            seg.distance_m += edge.distance
        else:
            segments.append(Segment(
                line=edge.line,
                start=a,
                end=b,
                station_names=[a, b],
                distance_m=edge.distance,
            ))
    return segments


def _build_transfer_points(network, segments):
    points = []
    for i in range(len(segments) - 1):
        station = segments[i].end
        points.append(TransferPoint(
            station=station,
            from_line=segments[i].line,
            to_line=segments[i + 1].line,
            station_lines=network.lines_of(station),
        ))
    return points


def find_route(network, start_raw, end_raw, mode="comprehensive",
               max_transfers=None, preferred_lines=None):
    """Compute the best route and fare between two stations.

    Args:
        network: SubwayNetwork instance.
        start_raw, end_raw: Station names as typed by the user.
        mode: Path query mode (see PathfindingConfig.MODES).
        max_transfers: Optional maximum number of transfers.
        preferred_lines: Optional list of preferred line names.

    Returns:
        RouteResult

    Raises:
        QueryError subclasses for every failure mode.
    """
    start, end = resolve_station_pair(network, start_raw, end_raw)

    try:
        config = PathfindingConfig(
            mode=mode,
            max_transfers=max_transfers,
            preferred_lines=list(preferred_lines or []),
        )
    except ValueError as exc:
        raise InvalidQueryError(str(exc)) from exc

    try:
        source_number = network.station_to_number[start]
        target_number = network.station_to_number[end]
        shortest = ShortestPath(network.graph, source_number, config)
        nodes, edges = shortest.path_with_edges(target_number)
    except Exception as exc:
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc

    if not edges:
        constraint = ""
        if max_transfers is not None:
            constraint = f" within {max_transfers} transfer(s)"
        raise RouteNotFoundError(f"No route found from '{start}' to '{end}'{constraint}")

    names = [network.number_to_name[n] for n in nodes]
    distance = sum(edge.distance for edge in edges)
    segments = _build_segments(names, edges)
    transfer_count = len(segments) - 1
    transfer_points = _build_transfer_points(network, segments)

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except Exception as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    lines = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    return RouteResult(
        start=start,
        end=end,
        mode=mode,
        max_transfers=max_transfers,
        preferred_lines=list(preferred_lines or []),
        station_names=names,
        distance_m=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_min=estimated,
        lines=lines,
        segments=segments,
        transfer_points=transfer_points,
    )
