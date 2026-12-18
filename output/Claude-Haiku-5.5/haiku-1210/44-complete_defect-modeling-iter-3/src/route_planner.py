"""Route planning service: connects the network, path search and fare modules."""

from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, PathSummary, Query, Route, Segment, TransferInfo
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath


def parse_preferred_lines(text: Optional[str]) -> List[str]:
    """Parse a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def analyze_segments(
    names: List[str], edges: List[Edge]
) -> Tuple[List[Segment], List[TransferInfo]]:
    """Group a path into per-line segments and identify transfer stations.

    Args:
        names: Station names along the path (length = len(edges) + 1).
        edges: Edges traversed, in order.

    Returns:
        ``(segments, transfers)``.
    """
    segments: List[Segment] = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(line=edge.line, stations=[names[index]]))
        segments[-1].stations.append(names[index + 1])

    transfers: List[TransferInfo] = []
    for index in range(1, len(segments)):
        previous = segments[index - 1]
        current = segments[index]
        transfers.append(
            TransferInfo(
                station=current.stations[0],
                from_line=previous.line,
                to_line=current.line,
            )
        )
    return segments, transfers


def plan_route(network: SubwayNetwork, query: Query) -> Route:
    """Compute the route, fare and travel estimates for a query.

    Raises:
        KeyError: If a station name is unknown.
        NoPathError: If no route satisfies the constraints.
        ValueError: On invalid query options.
    """
    start_number = network.station_number(query.start_station)
    end_number = network.station_number(query.end_station)
    config = PathfindingConfig(
        mode=query.mode,
        max_transfers=query.max_transfers,
        preferred_lines=parse_preferred_lines(query.line_preference),
    )
    search = ShortestPath(network.graph, start_number, config)
    numbers, edges = search.path_with_edges(end_number)
    names = [network.name_of(number) for number in numbers]

    segments, transfers = analyze_segments(names, edges)
    lines: List[str] = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    total_distance = float(sum(edge.distance for edge in edges))
    transfer_count = search.get_transfer_count(end_number)
    fare = Sum_money(total_distance)
    estimated = calculate_estimated_time(total_distance, transfer_count)

    return Route(
        stations=names,
        station_numbers=numbers,
        edges=edges,
        segments=segments,
        transfers=transfers,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        lines=lines,
        fare_yuan=fare,
        estimated_time_min=estimated,
    )


def summarize_route(route: Route) -> PathSummary:
    """Extract key figures from a route."""
    return PathSummary(
        total_distance_km=route.total_distance_m / 1000.0,
        total_fare_yuan=route.fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_min,
    )
