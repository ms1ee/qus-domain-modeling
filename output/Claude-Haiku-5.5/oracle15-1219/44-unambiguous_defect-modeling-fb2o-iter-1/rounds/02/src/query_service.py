"""Route query orchestration: validation, path search, transfers and fares."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Path, RouteQuery, Transfer
from network import SubwayNetwork
from pathfinding import (
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)

# Minimum-transfer routes may be at most this many times longer than the
# shortest route ("fewer transfers where reasonable").
MAX_DETOUR_RATIO: float = 1.5


class QueryError(Exception):
    """Raised when a query cannot be answered. The message is user-facing."""


def run_query(network: SubwayNetwork, query: RouteQuery) -> Path:
    """Answer a route query and return the resulting ``Path``.

    Raises:
        QueryError: For unknown stations, identical endpoints, unreachable
            routes, or fare calculation failures.
    """
    start_name = network.resolve_station(query.start_station)
    if start_name is None:
        raise QueryError(
            f"Starting station '{query.start_station}' does not exist, "
            "please check the station name"
        )
    end_name = network.resolve_station(query.end_station)
    if end_name is None:
        raise QueryError(
            f"Ending station '{query.end_station}' does not exist, "
            "please check the station name"
        )
    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(query.mode, query.max_transfers, query.line_preference)
    except ValueError as exc:
        raise QueryError(f"Invalid query settings: {exc}") from exc

    source = network.number_of(start_name)
    target = network.number_of(end_name)
    try:
        finder = _search(network, source, target, config)
        node_numbers, edges = finder.path_with_edges(target)
    except PathNotFoundError as exc:
        raise QueryError(
            f"No route from '{start_name}' to '{end_name}': {exc}"
        ) from exc
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    names = [network.name_of(number) for number in node_numbers]
    distance = float(sum(edge.weight for edge in edges))
    try:
        fare = Sum_money(distance)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    transfers = _find_transfers(names, edges)
    segments = _build_segments(names, edges)
    lines = _unique_lines(edges)
    estimated = calculate_estimated_time(distance, len(transfers))

    return Path(
        station_sequence=names,
        segments=segments,
        total_distance_meters=distance,
        total_fare=fare,
        transfer_count=len(transfers),
        estimated_time_minutes=estimated,
        transfers=transfers,
        lines=lines,
    )


def _search(
    network: SubwayNetwork,
    source: str,
    target: str,
    config: PathfindingConfig,
) -> ShortestPath:
    """Run the path search appropriate for the configured mode.

    For minimum-transfer mode, the search is limited to routes whose distance
    stays within ``MAX_DETOUR_RATIO`` of the shortest feasible route.
    """
    if config.mode != MODE_LEAST_TRANSFER:
        return ShortestPath(network.graph, source, config)

    baseline_config = PathfindingConfig(
        MODE_SHORTEST_DISTANCE, config.max_transfers, config.preferred_lines
    )
    baseline = ShortestPath(network.graph, source, baseline_config)
    baseline_distance = baseline.dist_to.get(target)
    if baseline_distance is None:
        raise PathNotFoundError("no route found")
    limit = max(baseline_distance * MAX_DETOUR_RATIO, baseline_distance)
    return ShortestPath(network.graph, source, config, distance_limit=limit)


def _find_transfers(names: Sequence[str], edges: Sequence[Edge]) -> List[Transfer]:
    """Identify line changes along the route."""
    transfers: List[Transfer] = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        current_line = edges[index].line
        if previous_line != current_line:
            transfers.append(
                Transfer(
                    station=names[index],
                    from_line=previous_line,
                    to_line=current_line,
                )
            )
    return transfers


def _build_segments(
    names: Sequence[str], edges: Sequence[Edge]
) -> List[Tuple[str, List[str]]]:
    """Group consecutive stations travelled on the same line."""
    if not edges:
        return []
    segments: List[Tuple[str, List[str]]] = []
    current_line = edges[0].line
    current_stations: List[str] = [names[0]]
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append((current_line, current_stations))
            current_line = edge.line
            current_stations = [names[index]]
        current_stations.append(names[index + 1])
    segments.append((current_line, current_stations))
    return segments


def _unique_lines(edges: Sequence[Edge]) -> List[str]:
    """Return unique line names in the order they are travelled."""
    result: List[str] = []
    for edge in edges:
        if edge.line not in result:
            result.append(edge.line)
    return result
