"""Query processing: input parsing, station resolution, route and fare computation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised for any user-facing query failure (input, station, path or fare errors)."""


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations served by the same line."""

    line: str
    start: str
    end: str
    stations: List[str]
    distance_m: float


@dataclass
class TransferPoint:
    """A station where the journey changes from one line to another."""

    station: str
    from_line: str
    to_line: str
    station_lines: List[str] = field(default_factory=list)


@dataclass
class RouteResult:
    """Complete result of a fare/route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    segments: List[RouteSegment]
    transfers: List[TransferPoint]
    lines: List[str]
    distance_m: float
    fare: int
    transfer_count: int
    estimated_time: float


def normalize_name(name: str) -> str:
    """Normalise a station name for lenient matching (ignores case and whitespace)."""
    return "".join(name.split()).lower()


def parse_query(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts.

    Raises:
        QueryError: if the separator is missing or a part is empty.
    """
    if text is None or text.count(";") != 1:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_station(network: SubwayNetwork, name: str, role: str) -> str:
    """Return the official station name matching ``name``.

    Args:
        role: "Starting" or "Ending", used in error messages.

    Raises:
        QueryError: if no station matches.
    """
    if network.has_station(name):
        return name
    target = normalize_name(name)
    matches = [s for s in network.station_names() if normalize_name(s) == target]
    if len(matches) == 1:
        return matches[0]
    raise QueryError(f"{role} station '{name}' does not exist, please check the station name")


def compute_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: Optional[PathfindingConfig] = None,
) -> RouteResult:
    """Compute the optimal route between two official station names.

    Raises:
        QueryError: on identical stations, unreachable targets, or calculation failures.
    """
    config = config if config is not None else PathfindingConfig()
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    source_no = network.station_number(start)
    target_no = network.station_number(end)

    try:
        sp = ShortestPath(network.graph, source_no, config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(target_no):
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the current settings"
        )

    try:
        nodes, edges = sp.path_with_edges(target_no)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    names = [network.station_name(n) for n in nodes]

    # Build line segments and transfer points from the edge sequence.
    segments: List[RouteSegment] = []
    i = 0
    while i < len(edges):
        j = i
        seg_distance = 0.0
        while j < len(edges) and edges[j].line == edges[i].line:
            seg_distance += edges[j].distance
            j += 1
        segments.append(
            RouteSegment(
                line=edges[i].line,
                start=names[i],
                end=names[j],
                stations=names[i:j + 1],
                distance_m=seg_distance,
            )
        )
        i = j

    transfers: List[TransferPoint] = []
    for k in range(1, len(segments)):
        station = segments[k].start
        transfers.append(
            TransferPoint(
                station=station,
                from_line=segments[k - 1].line,
                to_line=segments[k].line,
                station_lines=network.lines_of(station),
            )
        )

    lines: List[str] = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    distance = sum(edge.distance for edge in edges)
    transfer_count = len(transfers)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
    )


def run_query(network: SubwayNetwork, text: str, config: Optional[PathfindingConfig] = None) -> RouteResult:
    """Parse a raw 'Start; End' query string and compute its route."""
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    return compute_route(network, start, end, config)
