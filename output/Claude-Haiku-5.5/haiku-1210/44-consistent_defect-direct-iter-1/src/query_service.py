"""Query orchestration: parse user input, compute the route and fare.

The main entry point is :func:`run_query`, which returns a
:class:`QueryResult` that the report module renders in various formats.
"""

import re
from dataclasses import dataclass, field

from errors import FareError, InputFormatError, LogicError, NoPathError, SubwayError
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath

#: Accepted separators between starting and ending station (';' or ',').
SEPARATOR_PATTERN = re.compile(r"\s*[;,；，]\s*")


@dataclass
class TransferInfo:
    """One transfer: the station where the line changes."""

    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A maximal run of consecutive edges on the same line."""

    line: str
    start_station: str
    end_station: str
    stops: int
    distance: int


@dataclass
class QueryResult:
    """Everything computed for one query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    line_preference: list
    path: list
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    distance: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_time: float = 0.0
    notes: list = field(default_factory=list)


def parse_query(text):
    """Split a 'Starting Station; Ending Station' string into two names.

    Raises:
        InputFormatError: If the text does not contain exactly two non-empty
            names separated by ';' or ','.
    """
    if text is None or not str(text).strip():
        raise InputFormatError("empty input")
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(str(text).strip())]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError("Input format incorrect")
    return parts[0], parts[1]


def run_query(network, start_query, end_query, config=None):
    """Compute the route, transfers, distance, fare and time between two stations.

    Args:
        network: A :class:`network.SubwayNetwork`.
        start_query: User-supplied starting station name.
        end_query: User-supplied ending station name.
        config: Optional :class:`pathfinding.PathfindingConfig`.

    Returns:
        QueryResult: The computed result.

    Raises:
        StationNotFoundError: If a station name cannot be resolved.
        LogicError: If the start and end stations are the same.
        NoPathError: If no route exists under the configuration.
        FareError: If the fare cannot be computed.
    """
    config = config or PathfindingConfig()
    notes = []

    start, start_exact = network.resolve_station(start_query, "Starting")
    end, end_exact = network.resolve_station(end_query, "Ending")
    if not start_exact:
        notes.append(f"Starting station '{start_query}' matched to nearest station '{start}'")
    if not end_exact:
        notes.append(f"Ending station '{end_query}' matched to nearest station '{end}'")
    if start == end:
        raise LogicError("Starting station cannot be the same as the ending station")

    try:
        source_number = network.number_of(start)
        target_number = network.number_of(end)
        searcher = ShortestPath(network.graph, source_number, config)
        numbers, edges = searcher.path_with_edges(target_number)
    except SubwayError:
        raise
    except Exception as exc:  # defensive: wrap unexpected algorithm failures
        raise NoPathError(f"path calculation failed: {exc}") from exc

    path = [network.name_of(number) for number in numbers]
    distance = sum(edge.distance for edge in edges)

    transfers = []
    for index in range(len(edges) - 1):
        if edges[index].line != edges[index + 1].line:
            transfers.append(
                TransferInfo(path[index + 1], edges[index].line, edges[index + 1].line)
            )
    transfer_count = len(transfers)

    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end_index = index
        seg_distance = 0
        while end_index < len(edges) and edges[end_index].line == line:
            seg_distance += edges[end_index].distance
            end_index += 1
        segments.append(
            LineSegment(line, path[index], path[end_index], end_index - index, seg_distance)
        )
        index = end_index

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    try:
        fare = Sum_money(distance)
    except FareError:
        raise
    except Exception as exc:
        raise FareError(f"fare calculation failed: {exc}") from exc

    estimated_time = calculate_estimated_time(distance, transfer_count)

    return QueryResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        path=path,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
        notes=notes,
    )
