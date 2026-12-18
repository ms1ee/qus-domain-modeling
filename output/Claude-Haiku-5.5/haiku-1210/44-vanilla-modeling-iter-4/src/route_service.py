"""Route query service: validates a query and produces a ``Route`` result."""

from dataclasses import dataclass, field
from typing import Optional

from fare_calculator import MINUTES_PER_TRANSFER, Sum_money, calculate_estimated_time
from models import Route, Transfer
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a query cannot be answered (invalid input or no path)."""


@dataclass
class RouteQuery:
    """A passenger's route request."""

    start: str
    end: str
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: list = field(default_factory=list)


def _extract_transfers(stations, edges):
    """Identify line changes along the path."""
    transfers = []
    for index in range(1, len(edges)):
        previous, current = edges[index - 1], edges[index]
        if previous.line != current.line:
            transfers.append(Transfer(
                station_name=stations[index],
                from_line=previous.line,
                to_line=current.line,
                transfer_time_min=MINUTES_PER_TRANSFER,
                transfer_distance_m=0.0,
            ))
    return transfers


def find_route(network, query):
    """Compute the route for a query.

    Args:
        network: ``SubwayNetwork`` to search.
        query: ``RouteQuery`` describing the request.

    Returns:
        Route: Path, distance, transfers, fare, estimated time and score.

    Raises:
        RouteError: On invalid endpoints/options or when no path exists.
    """
    for name in (query.start, query.end):
        if not network.has_station(name):
            raise RouteError(f"Station '{name}' does not exist")
    if query.start == query.end:
        raise RouteError("Starting station cannot be the same as the ending station")
    if query.mode not in VALID_MODES:
        raise RouteError(f"Unknown query mode '{query.mode}'")
    line_names = set(network.line_names())
    unknown = [line for line in query.preferred_lines if line not in line_names]
    if unknown:
        raise RouteError(f"Unknown line preference: {', '.join(unknown)}")

    try:
        config = PathfindingConfig(query.mode, query.max_transfers, query.preferred_lines)
    except ValueError as exc:
        raise RouteError(str(exc)) from exc

    source = network.station_number(query.start)
    target = network.station_number(query.end)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path_to(target):
        if query.max_transfers is not None:
            raise RouteError(f"No route found within {query.max_transfers} transfer(s)")
        raise RouteError("No route found between the two stations")

    node_numbers, edges = search.path_with_edges(target)
    stations = [network.name_of(number) for number in node_numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfers = _extract_transfers(stations, edges)
    transfer_count = len(transfers)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return Route(
        stations=stations,
        edges=edges,
        total_distance=total_distance,
        transfer_count=transfer_count,
        estimated_time=calculate_estimated_time(total_distance, transfer_count),
        composite_score=search.get_composite_score(target),
        lines=lines,
        transfers=transfers,
        fare=Sum_money(total_distance),
    )
