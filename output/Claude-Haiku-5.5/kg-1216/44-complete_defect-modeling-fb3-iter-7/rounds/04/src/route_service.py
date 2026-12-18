"""Route planning service: combines pathfinding, fare calculation and summaries."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath  # noqa: F401


class InvalidQueryError(ValueError):
    """Raised when a query is logically invalid (e.g. identical start and end)."""


class FareCalculationError(RuntimeError):
    """Raised when the fare cannot be calculated for a route."""


@dataclass
class Query:
    start_station: str
    end_station: str
    mode: str


@dataclass
class TransferStop:
    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    line: str
    start_station: str
    end_station: str
    station_count: int
    distance_meters: float


@dataclass
class Route:
    query: Query
    station_names: list
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    involved_lines: list
    transfer_stations: list
    segments: list
    fare_yuan: int
    edges: list = field(default_factory=list)


@dataclass
class PathSummary:
    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_route(route):
    """Extract the key figures of a route into a PathSummary."""
    return PathSummary(
        total_distance_km=round(route.total_distance_meters / 1000.0, 2),
        total_fare=route.fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def _build_segments(names, edges):
    """Group consecutive edges served by the same line into line segments."""
    segments = []
    if not edges:
        return segments
    segment_start = 0
    segment_distance = 0.0
    for i, edge in enumerate(edges):
        segment_distance += edge.weight
        is_last = i == len(edges) - 1 or edges[i + 1].line != edge.line
        if is_last:
            segments.append(LineSegment(
                line=edge.line,
                start_station=names[segment_start],
                end_station=names[i + 1],
                station_count=(i + 1) - segment_start + 1,
                distance_meters=segment_distance,
            ))
            segment_start = i + 1
            segment_distance = 0.0
    return segments


def _build_transfers(names, edges):
    """Identify the stations where the line changes."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(TransferStop(names[i], edges[i - 1].line, edges[i].line))
    return transfers


def plan_route(network, start_name, end_name, config=None):
    """Compute the best route between two stations.

    Args:
        network: A SubwayNetwork instance.
        start_name: Starting station name (standardised internally).
        end_name: Ending station name (standardised internally).
        config: PathfindingConfig (defaults to shortest distance, no limits).

    Returns:
        Route: The computed route with fare and time estimates.

    Raises:
        StationNotFoundError: If a station name is unknown.
        InvalidQueryError: If start and end are the same station.
        PathNotFoundError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    if config is None:
        config = PathfindingConfig()

    start = network.resolve_station(start_name)
    end = network.resolve_station(end_name)
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")

    source_number = network.station_to_number[start]
    target_number = network.station_to_number[end]

    search = ShortestPath(network.graph, source_number, config)
    numbers, edges = search.path_with_edges(target_number)
    names = [network.number_to_station[n] for n in numbers]

    total_distance = sum(edge.weight for edge in edges)
    transfer_count = search.get_transfer_count(target_number)

    try:
        fare = Sum_money(total_distance)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    involved_lines = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    return Route(
        query=Query(start_station=start, end_station=end, mode=config.mode),
        station_names=names,
        total_distance_meters=float(total_distance),
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        involved_lines=involved_lines,
        transfer_stations=_build_transfers(names, edges),
        segments=_build_segments(names, edges),
        fare_yuan=fare,
        edges=edges,
    )
