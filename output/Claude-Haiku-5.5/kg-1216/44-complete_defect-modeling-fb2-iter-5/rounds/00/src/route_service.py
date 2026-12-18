"""Route query service.

Combines station name standardization, shortest path search, route
construction (segments and transfers) and fare calculation into a single
query operation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fare_calculator import Sum_money, calculate_estimated_time
from models import Query, Route, RouteSegment, Transfer
from pathfinding import PathfindingConfig, ShortestPath

SAME_STATION_MESSAGE = "Starting station cannot be the same as the ending station"


class QueryError(Exception):
    """Raised when a passenger query cannot be answered."""


@dataclass
class QueryResult:
    """A query together with the computed route.

    Attributes:
        query: The Query describing the request.
        route: The computed Route (including fare).
    """

    query: Query
    route: Route


def build_segments(names, edges):
    """Group a station path into continuous single-line segments.

    Args:
        names: Station names along the path (length = len(edges) + 1).
        edges: Edges traversed along the path.

    Returns:
        list of RouteSegment.
    """
    segments = []
    if not edges:
        return segments
    start = 0
    for index in range(1, len(edges) + 1):
        if index == len(edges) or edges[index].line != edges[start].line:
            segment_edges = edges[start:index]
            segments.append(
                RouteSegment(
                    line_name=edges[start].line,
                    start_station=names[start],
                    end_station=names[index],
                    station_count=index - start + 1,
                    distance_m=float(sum(edge.distance for edge in segment_edges)),
                )
            )
            start = index
    return segments


def find_route(network, origin_input, destination_input, config=None):
    """Compute the best route between two stations.

    Args:
        network: SubwayNetwork providing the graph and station names.
        origin_input: Starting station name (any accepted spelling).
        destination_input: Ending station name (any accepted spelling).
        config: PathfindingConfig (defaults to shortest distance, no limits).

    Returns:
        QueryResult with the query and the complete route.

    Raises:
        QueryError: On unknown stations, identical endpoints, unreachable
            destinations or calculation failures.
    """
    config = config if config is not None else PathfindingConfig()

    origin = network.standardize_station_name(origin_input)
    if origin is None:
        raise QueryError(
            f"Starting station '{origin_input}' does not exist, please check the station name"
        )
    destination = network.standardize_station_name(destination_input)
    if destination is None:
        raise QueryError(
            f"Ending station '{destination_input}' does not exist, please check the station name"
        )
    if origin == destination:
        raise QueryError(SAME_STATION_MESSAGE)

    source_number = network.number_of(origin)
    target_number = network.number_of(destination)

    try:
        shortest = ShortestPath(network.graph, source_number, config)
        if not shortest.has_path(target_number):
            raise QueryError(
                f"No route found from '{origin}' to '{destination}' under the current settings"
            )
        nodes, edges = shortest.path_with_edges(target_number)
        transfer_count = shortest.get_transfer_count(target_number)
    except (KeyError, ValueError, IndexError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    names = [network.name_of(number) for number in nodes]
    segments = build_segments(names, edges)
    transfers = [
        Transfer(
            station_name=segments[index].start_station,
            from_line=segments[index - 1].line_name,
            to_line=segments[index].line_name,
        )
        for index in range(1, len(segments))
    ]
    total_distance = float(sum(edge.distance for edge in edges))
    involved_lines = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except ValueError as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    route = Route(
        station_sequence=names,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        involved_lines=involved_lines,
        estimated_time_minutes=estimated_time,
        mode=config.mode,
        segments=segments,
        transfers=transfers,
        fare_yuan=fare,
    )
    query = Query(
        origin=origin,
        destination=destination,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
        timestamp=datetime.now(),
    )
    return QueryResult(query=query, route=route)
