"""Query orchestration: path computation, segment extraction, fare and summary."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import ShortestPath


class QueryError(Exception):
    """Raised when a query cannot be completed (unknown station, no route, etc.)."""


@dataclass
class Segment:
    """A contiguous ride on one line."""

    line: str
    start: str
    end: str
    distance_m: float
    stations: int


@dataclass
class TransferInfo:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class QueryResult:
    """Complete result of a single route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    path: List[str]
    segments: List[Segment]
    transfers: List[TransferInfo]
    lines: List[str]
    total_distance_m: float
    transfer_count: int
    fare: int
    estimated_time_minutes: float


@dataclass
class PathSummary:
    """Key figures extracted from a query result."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def run_query(manager, start, end, config):
    """Compute the route between two official station names.

    Args:
        manager: DataManager providing the graph and lookup tables.
        start: Official starting station name.
        end: Official ending station name.
        config: PathfindingConfig for the query.

    Returns:
        QueryResult

    Raises:
        QueryError: On invalid stations, unreachable destinations, or
            fare/time calculation failures.
    """
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    src = manager.station_to_number.get(start)
    dst = manager.station_to_number.get(end)
    if src is None:
        raise QueryError(f"Starting station '{start}' does not exist, please check the station name")
    if dst is None:
        raise QueryError(f"Ending station '{end}' does not exist, please check the station name")

    try:
        sp = ShortestPath(manager.graph, src, config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path(dst):
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the current settings")

    nodes, edges = sp.path_with_edges(dst)
    path = [manager.number_to_name[n] for n in nodes]

    segments = []
    transfers = []
    for i, edge in enumerate(edges):
        if i == 0 or edge.line != edges[i - 1].line:
            if i > 0:
                transfers.append(TransferInfo(path[i], edges[i - 1].line, edge.line))
            segments.append(Segment(edge.line, path[i], path[i + 1],
                                    float(edge.weight), 2))
        else:
            seg = segments[-1]
            seg.end = path[i + 1]
            seg.distance_m += edge.weight
            seg.stations += 1

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    total = float(sum(e.weight for e in edges))
    transfer_count = sp.get_transfer_count(dst)
    try:
        fare = Sum_money(total)
        est = calculate_estimated_time(total, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare or time calculation failed: {exc}") from exc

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
        total_distance_m=total,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_minutes=est,
    )


def summarize(result):
    """Extract key information from a QueryResult.

    Returns:
        PathSummary with distance in kilometers, fare, transfers and time.
    """
    return PathSummary(
        total_distance_km=round(result.total_distance_m / 1000.0, 3),
        total_fare=result.fare,
        transfer_count=result.transfer_count,
        estimated_time_minutes=round(result.estimated_time_minutes, 2),
    )
