"""Route computation service: combines the network, path search and fare calculation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from src.fare_calculator import Sum_money, calculate_estimated_time
from src.models import Edge, Route, Transfer
from src.pathfinding import PathfindingConfig, ShortestPath

if TYPE_CHECKING:  # pragma: no cover
    from src.network import SubwayNetwork


class RouteError(Exception):
    """Base class for route query failures; the message is user-facing."""


class StationNotFoundError(RouteError):
    """Raised when a station name is not part of the network."""


class RouteNotFoundError(RouteError):
    """Raised when no route satisfies the query constraints."""


class CalculationError(RouteError):
    """Raised when path or fare calculation fails unexpectedly."""


def _find_transfers(names: list[str], edges: list[Edge]) -> list[Transfer]:
    """Return the line changes along a path."""
    transfers: list[Transfer] = []
    for idx in range(len(edges) - 1):
        if edges[idx].line != edges[idx + 1].line:
            transfers.append(
                Transfer(
                    station_name=names[idx + 1],
                    from_line=edges[idx].line,
                    to_line=edges[idx + 1].line,
                )
            )
    return transfers


def compute_route(network: "SubwayNetwork", start_name: str, end_name: str,
                  config: Optional[PathfindingConfig] = None) -> Route:
    """Compute the optimal route, transfers, fare and time between two stations.

    Args:
        network: The loaded subway network.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: Path query configuration (mode, transfer limit, preferences).

    Returns:
        A populated ``Route``.

    Raises:
        RouteError: Subclasses describe invalid stations, unreachable routes
            and calculation failures.
    """
    config = config or PathfindingConfig()
    if start_name == end_name:
        raise RouteError("Starting station cannot be the same as the ending station")
    if start_name not in network.station_to_number:
        raise StationNotFoundError(
            f"Starting station '{start_name}' does not exist, please check the station name"
        )
    if end_name not in network.station_to_number:
        raise StationNotFoundError(
            f"Ending station '{end_name}' does not exist, please check the station name"
        )

    source = network.number_of(start_name)
    target = network.number_of(end_name)
    try:
        search = ShortestPath(network.graph, source, config)
        if not search.has_path(target):
            raise RouteNotFoundError(f"No route found from '{start_name}' to '{end_name}'")
        numbers, edges = search.path_with_edges(target)
    except RouteError:
        raise
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise CalculationError(f"Path calculation failed: {exc}") from exc

    names = [network.name_of(num) for num in numbers]
    transfers = _find_transfers(names, edges)
    transfer_count = len(transfers)
    if config.max_transfers is not None and transfer_count > config.max_transfers:
        raise RouteNotFoundError(
            f"No route found within the maximum of {config.max_transfers} transfer(s)"
        )

    total_distance = float(sum(edge.distance for edge in edges))
    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except Exception as exc:
        raise CalculationError(f"Fare calculation failed: {exc}") from exc

    lines: list[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return Route(
        start_station=start_name,
        end_station=end_name,
        mode=config.mode,
        station_names=names,
        edges=edges,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        transfers=transfers,
        lines=lines,
        fare=fare,
        estimated_time_minutes=estimated_time,
    )
