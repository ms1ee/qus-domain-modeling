"""Route planning service: combines pathfinding, fare and time estimates."""

from dataclasses import dataclass, field
from typing import Optional

from errors import FareCalculationError, InvalidQueryError, NoRouteError
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class Segment:
    """A continuous ride on one line between two stations."""
    line: str
    start: str
    end: str
    stop_count: int      # number of stations including both endpoints
    distance_m: int


@dataclass
class Transfer:
    """A line change at a station."""
    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete result of a route query."""
    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    stations: list = field(default_factory=list)
    distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_minutes: float = 0.0
    lines: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)


def _analyse_route(stations, edges):
    """Derive line segments, transfer stations and involved lines from a path."""
    segments = []
    transfers = []
    lines = []
    segment_start = 0
    segment_distance = 0

    for i, edge in enumerate(edges):
        if edge.line not in lines:
            lines.append(edge.line)
        if i > 0 and edge.line != edges[i - 1].line:
            segments.append(Segment(
                line=edges[i - 1].line,
                start=stations[segment_start],
                end=stations[i],
                stop_count=i - segment_start + 1,
                distance_m=segment_distance,
            ))
            transfers.append(Transfer(stations[i], edges[i - 1].line, edge.line))
            segment_start = i
            segment_distance = 0
        segment_distance += edge.distance

    segments.append(Segment(
        line=edges[-1].line,
        start=stations[segment_start],
        end=stations[-1],
        stop_count=len(edges) - segment_start + 1,
        distance_m=segment_distance,
    ))
    return segments, transfers, lines


def plan_route(network, start_name, end_name, config=None) -> RouteResult:
    """Compute the optimal route between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Starting station name (will be standardized).
        end_name: Ending station name (will be standardized).
        config: PathfindingConfig; defaults to shortest-distance mode.

    Returns:
        A RouteResult with stations, distance, fare, transfers and time estimate.

    Raises:
        StationNotFoundError: If a station name does not exist.
        InvalidQueryError: If start and end are the same station.
        NoRouteError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    config = config or PathfindingConfig()
    start_number = network.get_station_number(start_name)
    end_number = network.get_station_number(end_name)
    if start_number == end_number:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")

    path = ShortestPath(network.graph, start_number, config)
    numbers, edges = path.path_with_edges(end_number)
    if not edges:
        constraint = ""
        if config.max_transfers is not None:
            constraint = f" within {config.max_transfers} transfer(s)"
        raise NoRouteError(
            f"No route found from '{network.get_station_name(start_number)}' to "
            f"'{network.get_station_name(end_number)}'{constraint}")

    stations = [network.get_station_name(n) for n in numbers]
    distance = sum(edge.distance for edge in edges)
    segments, transfers, lines = _analyse_route(stations, edges)

    try:
        fare = Sum_money(distance)
        minutes = calculate_estimated_time(distance, len(transfers))
    except ValueError as exc:
        raise FareCalculationError(f"Unable to calculate fare: {exc}") from exc

    return RouteResult(
        start=stations[0],
        end=stations[-1],
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
        stations=stations,
        distance_m=distance,
        fare=fare,
        transfer_count=len(transfers),
        estimated_minutes=minutes,
        lines=lines,
        segments=segments,
        transfers=transfers,
    )
