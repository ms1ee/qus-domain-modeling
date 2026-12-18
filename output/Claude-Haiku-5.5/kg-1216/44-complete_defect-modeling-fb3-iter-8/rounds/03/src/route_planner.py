"""Route planning: shortest path, route segments, transfers, fare and time.

This module combines the path finder with the fare calculator and produces a
``Route`` object that the report generator can render.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from .errors import (
    FareCalculationError,
    InvalidQueryError,
    PathCalculationError,
    RouteNotFoundError,
    StationNotFoundError,
)
from .fare_calculator import Sum_money, calculate_estimated_time
from .models import Edge, Fare, Query, Route, RouteSegment, TransferInfo
from .pathfinding import PathfindingConfig, ShortestPath
from .subway_network import SubwayNetwork


def build_segments(names: Sequence[str], edges: Sequence[Edge]) -> List[RouteSegment]:
    """Group consecutive edges operated by the same line into route segments.

    Args:
        names: Station names along the path (``len(edges) + 1`` items).
        edges: Edges traversed, in order.

    Returns:
        The list of segments in travel order.
    """
    segments: List[RouteSegment] = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end = index
        distance = 0.0
        while end < len(edges) and edges[end].line == line:
            distance += edges[end].weight
            end += 1
        segments.append(RouteSegment(
            start_station=names[index],
            end_station=names[end],
            line=line,
            distance_m=distance,
            stations=list(names[index:end + 1]),
        ))
        index = end
    return segments


def build_transfers(segments: Sequence[RouteSegment]) -> List[TransferInfo]:
    """Derive transfer stations from consecutive segments."""
    transfers: List[TransferInfo] = []
    for previous, current in zip(segments, segments[1:]):
        transfers.append(TransferInfo(
            station=current.start_station,
            from_line=previous.line,
            to_line=current.line,
        ))
    return transfers


def _unique_lines(segments: Sequence[RouteSegment]) -> List[str]:
    """Return the lines used by the route, in order of first use."""
    lines: List[str] = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)
    return lines


def _no_route_message(start: str, end: str, config: PathfindingConfig) -> str:
    """Build a descriptive message for an unreachable destination."""
    if config.max_transfers is not None:
        return (f"No route found from '{start}' to '{end}' within "
                f"{config.max_transfers} transfer(s)")
    return f"No route found from '{start}' to '{end}'"


def plan_route(network: SubwayNetwork, start_name: str, end_name: str,
               config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the complete route between two stations.

    Args:
        network: The subway network to search.
        start_name: Starting station name (lenient matching is applied).
        end_name: Ending station name (lenient matching is applied).
        config: Search configuration (mode, transfer limit, line preference).

    Returns:
        A ``Route`` with stations, segments, transfers, distance, fare and time.

    Raises:
        StationNotFoundError: If a station name is unknown.
        InvalidQueryError: If start and end are the same station.
        RouteNotFoundError: If no path satisfies the constraints.
        PathCalculationError: If the path computation fails unexpectedly.
        FareCalculationError: If the fare calculation fails.
    """
    config = config if config is not None else PathfindingConfig()

    start = network.standardize_station_name(start_name)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.standardize_station_name(end_name)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")

    source = network.station_to_number[start]
    target = network.station_to_number[end]

    try:
        searcher = ShortestPath(network.graph, source, config)
        if not searcher.has_path(target):
            raise RouteNotFoundError(_no_route_message(start, end, config))
        node_ids, edges = searcher.path_with_edges(target)
        transfer_count = searcher.get_transfer_count(target)
    except RouteNotFoundError:
        raise
    except (KeyError, ValueError, IndexError) as exc:
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc

    names = [network.number_to_name[node] for node in node_ids]
    segments = build_segments(names, edges)
    transfers = build_transfers(segments)
    total_distance = sum(edge.weight for edge in edges)

    try:
        amount = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    fare = Fare(amount_yuan=amount, distance_km=round(total_distance / 1000.0, 3))
    query = Query(start_station=start, end_station=end,
                  mode=config.mode, timestamp=datetime.now())

    return Route(
        query=query,
        stations=names,
        segments=segments,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        transfers=transfers,
        involved_lines=_unique_lines(segments),
        fare=fare,
        estimated_time_min=estimated_time,
    )
