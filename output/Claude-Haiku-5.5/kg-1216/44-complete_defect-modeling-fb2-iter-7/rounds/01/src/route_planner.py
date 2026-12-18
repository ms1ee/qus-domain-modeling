"""Route planning service combining path search, fare and time estimation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from models import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, PathfindingConfig, ShortestPath


class RoutePlanningError(Exception):
    """Raised when a route cannot be planned or priced."""


@dataclass
class RouteSegment:
    """A continuous ride on one line.

    Attributes:
        line: Line name.
        start_station: First station of the ride.
        end_station: Last station of the ride (a transfer point unless it is the destination).
        station_names: All stations passed, from start to end inclusive.
        distance_meters: Distance travelled on this segment.
    """

    line: str
    start_station: str
    end_station: str
    station_names: list = field(default_factory=list)
    distance_meters: float = 0.0


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: object
    preferred_lines: list
    station_names: list
    segments: list
    transfer_stations: list
    lines: list
    total_distance_meters: float
    transfer_count: int
    fare_yuan: int
    estimated_time_minutes: float


def _make_segment(names, edges, first, last, line):
    """Create a segment covering edges[first:last] (stations names[first..last])."""
    return RouteSegment(
        line=line,
        start_station=names[first],
        end_station=names[last],
        station_names=names[first:last + 1],
        distance_meters=float(sum(edge.weight for edge in edges[first:last])),
    )


def build_segments(names, edges):
    """Group consecutive edges with the same line into route segments."""
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    start_index = 0
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(_make_segment(names, edges, start_index, index, current_line))
            current_line = edge.line
            start_index = index
    segments.append(_make_segment(names, edges, start_index, len(edges), current_line))
    return segments


def plan_route(network, start_name, end_name, mode=MODE_SHORTEST_DISTANCE,
               max_transfers=None, preferred_lines=None):
    """Plan the best route between two official station names.

    Args:
        network: The ``SubwayNetwork`` to search.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        mode: Query mode (see ``pathfinding``).
        max_transfers: Optional maximum number of transfers.
        preferred_lines: Optional list of preferred line names.

    Returns:
        RouteResult: The planned route with fare and time estimates.

    Raises:
        RoutePlanningError: If names are invalid, no route exists, or pricing fails.
    """
    start = network.standardize_name(start_name)
    end = network.standardize_name(end_name)
    if start is None:
        raise RoutePlanningError(f"Starting station '{start_name}' does not exist")
    if end is None:
        raise RoutePlanningError(f"Ending station '{end_name}' does not exist")
    if start == end:
        raise RoutePlanningError("Starting station cannot be the same as the ending station")

    config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                               preferred_lines=preferred_lines)
    try:
        source_number = network.number_of(start)
        target_number = network.number_of(end)
        search = ShortestPath(network.graph, source_number, config)
    except (ValueError, KeyError) as exc:
        raise RoutePlanningError(f"Path calculation failed: {exc}") from exc

    if not search.has_path(target_number):
        limit_note = ""
        if max_transfers is not None:
            limit_note = f" within {max_transfers} transfer(s)"
        raise RoutePlanningError(f"No route found from '{start}' to '{end}'{limit_note}")

    station_numbers, edges = search.path_with_edges(target_number)
    names = [network.name_of(number) for number in station_numbers]
    segments = build_segments(names, edges)
    transfer_count = search.get_transfer_count(target_number)
    total_distance = float(sum(edge.weight for edge in edges))

    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RoutePlanningError(f"Fare calculation failed: {exc}") from exc

    transfer_stations = [segment.end_station for segment in segments[:-1]]
    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    return RouteResult(
        start_station=start,
        end_station=end,
        mode=mode,
        max_transfers=max_transfers,
        preferred_lines=list(preferred_lines or []),
        station_names=names,
        segments=segments,
        transfer_stations=transfer_stations,
        lines=lines,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        fare_yuan=fare,
        estimated_time_minutes=estimated_time,
    )
