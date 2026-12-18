"""Route planning service that combines path search, transfers and fare."""

from __future__ import annotations

from typing import List, Optional, Set, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Route, Transfer
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath, count_transfers


class RoutePlanningError(Exception):
    """Base error for failures while planning a route."""


class PathNotFoundError(RoutePlanningError):
    """Raised when no path satisfies the query constraints."""


class FareCalculationError(RoutePlanningError):
    """Raised when the fare for a route cannot be computed."""


def plan_route(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """Compute the best route between two official station names.

    Args:
        network: The subway network.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: Path query configuration.

    Returns:
        A ``Route`` with stations, distance, transfers, time and fare.

    Raises:
        RoutePlanningError: On invalid input or path calculation failure.
        PathNotFoundError: If no path satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    config = config if config is not None else PathfindingConfig()
    try:
        start_num = network.station_number(start_name)
        end_num = network.station_number(end_name)
    except KeyError as exc:
        raise RoutePlanningError(str(exc.args[0]) if exc.args else str(exc)) from exc
    if start_num == end_num:
        raise RoutePlanningError("Starting station cannot be the same as the ending station")

    try:
        sp = ShortestPath(network.graph, start_num, config)
    except ValueError as exc:
        raise RoutePlanningError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(end_num):
        raise PathNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' "
            f"under the given constraints"
        )

    nodes, edges = sp.path_with_edges(end_num)
    if not nodes:
        raise RoutePlanningError("Path reconstruction produced an empty route")

    stations = [network.station_name(n) for n in nodes]
    distance = float(sum(edge.distance for edge in edges))
    transfer_count = count_transfers(edges)

    transfers: List[Transfer] = []
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append(
                Transfer(
                    station=stations[index],
                    from_line=edges[index - 1].line,
                    to_line=edges[index].line,
                )
            )

    lines: List[str] = []
    seen: Set[str] = set()
    for edge in edges:
        if edge.line not in seen:
            seen.add(edge.line)
            lines.append(edge.line)

    try:
        fare = Sum_money(distance)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    estimated_time = calculate_estimated_time(distance, transfer_count)

    return Route(
        stations=stations,
        edges=edges,
        total_distance_meters=distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        fare_yuan=fare,
        lines=lines,
        transfers=transfers,
    )
