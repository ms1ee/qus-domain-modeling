"""Route query service: ties path search, fare calculation and summaries together."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class PathCalculationError(Exception):
    """Raised when the path search fails unexpectedly."""


class FareCalculationError(Exception):
    """Raised when the fare or time estimate cannot be computed."""


@dataclass
class Segment:
    """A continuous ride on one line."""
    line: str
    start: str
    end: str
    hops: int = 0       # number of inter-station intervals travelled
    distance: int = 0   # meters


@dataclass
class TransferInfo:
    """A transfer at a station from one line to another."""
    station: str
    from_line: str
    to_line: str


@dataclass
class QueryResult:
    """Complete result of one route query."""
    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str] = field(default_factory=list)
    found: bool = False
    message: str = ""
    stations: List[str] = field(default_factory=list)
    segments: List[Segment] = field(default_factory=list)
    transfers: List[TransferInfo] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    distance: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_time: float = 0.0


def build_segments(stations, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(edge.line, stations[i], stations[i]))
        seg = segments[-1]
        seg.end = stations[i + 1]
        seg.hops += 1
        seg.distance += edge.distance
    return segments


def build_transfers(stations, edges):
    """Return the transfer stations where the line changes."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(TransferInfo(stations[i], edges[i - 1].line, edges[i].line))
    return transfers


def run_query(network, start, end, config=None):
    """Compute the route, fare and summary between two official station names.

    Args:
        network: A network.SubwayNetwork instance.
        start: Official starting station name.
        end: Official ending station name.
        config: PathfindingConfig (defaults to shortest distance, no limits).

    Returns:
        QueryResult. If no route satisfies the constraints, ``found`` is False.

    Raises:
        ValueError: If start and end are the same station.
        PathCalculationError: If the path search fails.
        FareCalculationError: If the fare calculation fails.
    """
    if config is None:
        config = PathfindingConfig()
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.number_of(start)
    target = network.number_of(end)
    try:
        searcher = ShortestPath(network.graph, source, config)
        nodes, edges = searcher.path_with_edges(target)
        transfer_count = searcher.get_transfer_count(target)
    except (ValueError, KeyError) as exc:
        raise PathCalculationError(f"path calculation failed: {exc}") from exc

    result = QueryResult(start=start, end=end, mode=config.mode,
                         max_transfers=config.max_transfers,
                         line_preference=list(config.preferred_lines))
    if not nodes:
        result.found = False
        result.message = "no route satisfies the given constraints"
        return result

    stations = [network.name_of(n) for n in nodes]
    distance = sum(edge.distance for edge in edges)
    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, transfer_count)
    except (ValueError, TypeError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    lines = list(dict.fromkeys(edge.line for edge in edges))
    result.found = True
    result.stations = stations
    result.segments = build_segments(stations, edges)
    result.transfers = build_transfers(stations, edges)
    result.lines = lines
    result.distance = distance
    result.fare = fare
    result.transfer_count = transfer_count
    result.estimated_time = estimated
    return result
