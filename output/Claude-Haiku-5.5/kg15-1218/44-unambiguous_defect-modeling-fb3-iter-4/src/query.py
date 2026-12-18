"""Route query: combines path search, fare calculation and summaries."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import NoPathError, PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Base class for user-facing query errors."""


class StationNotFoundError(QueryError):
    """Raised when a station name does not match any known station."""

    def __init__(self, role: str, name: str):
        self.role = role
        self.name = name
        super().__init__(
            f"{role} station '{name}' does not exist, please check the station name"
        )


class SameStationError(QueryError):
    """Raised when the starting and ending stations are identical."""

    def __init__(self):
        super().__init__("Starting station cannot be the same as the ending station")


@dataclass
class LineSegment:
    """A maximal run of consecutive edges on the same line."""

    line: str
    start: str
    end: str
    stop_count: int
    distance_m: float


@dataclass
class TransferInfo:
    """A transfer point where the rider changes from one line to another."""

    station: str
    from_line: str
    to_line: str
    station_lines: List[str] = field(default_factory=list)


@dataclass
class RouteResult:
    """Complete answer to a route query."""

    start: str
    end: str
    mode: str
    max_transfers: int
    line_preference: List[str]
    stations: List[str]
    segments: List[LineSegment]
    transfers: List[TransferInfo]
    lines: List[str]
    total_distance_m: float
    transfer_count: int
    fare_yuan: int
    estimated_time_min: float


@dataclass
class PathSummary:
    """Key figures extracted from a :class:`RouteResult`."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


def _build_segments(stations, edges) -> List[LineSegment]:
    """Group consecutive edges by line into :class:`LineSegment` objects."""
    segments: List[LineSegment] = []
    for index, edge in enumerate(edges):
        next_station = stations[index + 1]
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.end = next_station
            segment.stop_count += 1
            segment.distance_m += edge.distance
        else:
            segments.append(LineSegment(
                line=edge.line,
                start=stations[index],
                end=next_station,
                stop_count=1,
                distance_m=edge.distance,
            ))
    return segments


def _build_transfers(network, segments) -> List[TransferInfo]:
    """Create transfer records at each boundary between segments."""
    transfers = []
    for current, following in zip(segments, segments[1:]):
        station = current.end
        transfers.append(TransferInfo(
            station=station,
            from_line=current.line,
            to_line=following.line,
            station_lines=network.lines_of(station),
        ))
    return transfers


def query_route(network, start_name, end_name,
                config: Optional[PathfindingConfig] = None) -> RouteResult:
    """Compute the route, transfers, fare and time between two stations.

    Args:
        network: A :class:`network.SubwayNetwork`.
        start_name: Starting station name (user input, standardized here).
        end_name: Ending station name (user input, standardized here).
        config: Path query configuration. Defaults to comprehensive mode.

    Returns:
        A :class:`RouteResult`.

    Raises:
        StationNotFoundError: If either station is unknown.
        SameStationError: If start and end are the same station.
        NoPathError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    start = network.resolve_station(start_name)
    if start is None:
        raise StationNotFoundError("Starting", str(start_name).strip())
    end = network.resolve_station(end_name)
    if end is None:
        raise StationNotFoundError("Ending", str(end_name).strip())
    if start == end:
        raise SameStationError()

    source_number = network.number_of(start)
    target_number = network.number_of(end)
    search = ShortestPath(network.graph, source_number, config)
    if not search.has_path(target_number):
        raise NoPathError(
            f"No route found from '{start}' to '{end}' "
            f"within {config.max_transfers} transfer(s)"
        )

    nodes, edges = search.path_with_edges(target_number)
    stations = [network.name_of(number) for number in nodes]
    segments = _build_segments(stations, edges)
    transfers = _build_transfers(network, segments)

    lines: List[str] = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    total_distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target_number)
    fare = Sum_money(total_distance)
    estimated = calculate_estimated_time(total_distance, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=stations,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        fare_yuan=fare,
        estimated_time_min=estimated,
    )


def summarize(result: RouteResult) -> PathSummary:
    """Extract key figures from a route result."""
    return PathSummary(
        total_distance_km=round(result.total_distance_m / 1000.0, 3),
        total_fare_yuan=result.fare_yuan,
        transfer_count=result.transfer_count,
        estimated_time_minutes=result.estimated_time_min,
    )
