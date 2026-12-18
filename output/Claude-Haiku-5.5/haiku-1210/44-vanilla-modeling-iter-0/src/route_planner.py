"""Route planning: runs the path search and assembles a complete Route object."""
from __future__ import annotations

from typing import List, Tuple

from data_manager import DataManager
from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
from models import Edge, Route, Segment, Summary, TransferInfo
from pathfinding import NoPathError, PathfindingConfig, ShortestPath


def build_segments(station_names: List[str], edges: List[Edge]) -> Tuple[List[Segment], List[TransferInfo]]:
    """Group consecutive edges on the same line into segments and detect transfers.

    Args:
        station_names: Ordered station names along the path (len = len(edges) + 1).
        edges: Ordered edges of the path.

    Returns:
        A tuple (segments, transfers).
    """
    segments: List[Segment] = []
    transfers: List[TransferInfo] = []
    if not edges:
        return segments, transfers
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            block = edges[start:i]
            stations = station_names[start:i + 1]
            segments.append(Segment(
                line_name=edges[start].line,
                distance=sum(e.distance for e in block),
                station_count=len(stations),
                stations=stations,
            ))
            if i < len(edges):
                transfers.append(TransferInfo(
                    station_name=station_names[i],
                    from_line=edges[start].line,
                    to_line=edges[i].line,
                ))
            start = i
    return segments, transfers


def plan_route(manager: DataManager, start_name: str, end_name: str, config: PathfindingConfig) -> Route:
    """Compute the route between two official station names.

    Raises:
        NoPathError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    src = manager.number_of(start_name)
    dst = manager.number_of(end_name)
    search = ShortestPath(manager.graph, src, config)
    try:
        numbers, edges = search.path_with_edges(dst)
    except NoPathError as exc:
        limit = ""
        if config.max_transfers is not None:
            limit = f" with at most {config.max_transfers} transfer(s)"
        raise NoPathError(f"No route found from '{start_name}' to '{end_name}'{limit}") from exc

    names = [manager.name_of(n) for n in numbers]
    segments, transfers = build_segments(names, edges)
    distance = search.dist_to[dst]
    transfer_count = search.get_transfer_count(dst)
    try:
        fare = Sum_money(distance)
    except FareCalculationError:
        raise
    except ValueError as exc:
        raise FareCalculationError(str(exc)) from exc
    estimated = calculate_estimated_time(distance, transfer_count)

    lines: List[str] = []
    for segment in segments:
        if segment.line_name not in lines:
            lines.append(segment.line_name)

    return Route(
        start=start_name,
        end=end_name,
        mode=config.mode,
        station_names=names,
        segments=segments,
        transfers=transfers,
        total_distance=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time=estimated,
        lines=lines,
    )


def build_summary(route: Route) -> Summary:
    """Extract the key figures of a route: distance (km), fare, transfers and time."""
    return Summary(
        total_distance_km=route.total_distance / 1000.0,
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time,
    )
