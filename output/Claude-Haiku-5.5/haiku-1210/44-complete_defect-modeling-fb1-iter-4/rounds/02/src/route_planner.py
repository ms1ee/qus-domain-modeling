"""Route planning: turns a Query into a fully described Route."""

from __future__ import annotations

from typing import List, Optional

from src.data_loader import Network
from src.fare_calculator import Sum_money, calculate_estimated_time
from src.models import Query, Route, RouteSegment, TransferInfo
from src.pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def plan_route(network: Network, query: Query) -> Route:
    """Compute the optimal route for ``query`` and assemble the Route result.

    Raises ValueError for unknown stations or identical endpoints and
    PathNotFoundError if no route satisfies the constraints.
    """
    start_name = query.start_station.strip()
    end_name = query.end_station.strip()
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")
    if start_name not in network.name_to_number:
        raise ValueError(f"unknown station {start_name!r}")
    if end_name not in network.name_to_number:
        raise ValueError(f"unknown station {end_name!r}")

    source = network.name_to_number[start_name]
    target = network.name_to_number[end_name]
    config = PathfindingConfig(
        mode=query.mode,
        max_transfers=query.max_transfers,
        preferred_lines=parse_line_preference(query.line_preference),
    )
    sp = ShortestPath(network.graph, source, config)
    node_ids, edges = sp.path_with_edges(target)
    if not edges:
        raise PathNotFoundError("start and end stations resolve to the same node")

    names = [network.number_to_name[node] for node in node_ids]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = sp.get_transfer_count(target)

    transfers: List[TransferInfo] = []
    for idx in range(1, len(edges)):
        if edges[idx - 1].line != edges[idx].line:
            transfers.append(
                TransferInfo(
                    station=names[idx],
                    from_line=edges[idx - 1].line,
                    to_line=edges[idx].line,
                )
            )

    segments: List[RouteSegment] = []
    current_line = edges[0].line
    current_stations = [names[0]]
    for idx, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(RouteSegment(line=current_line, stations=current_stations))
            current_line = edge.line
            current_stations = [names[idx]]
        current_stations.append(names[idx + 1])
    segments.append(RouteSegment(line=current_line, stations=current_stations))

    lines_used: List[str] = []
    for edge in edges:
        if edge.line not in lines_used:
            lines_used.append(edge.line)

    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    return Route(
        station_sequence=names,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        fare_yuan=fare,
        lines_used=lines_used,
        transfers=transfers,
        segments=segments,
    )
