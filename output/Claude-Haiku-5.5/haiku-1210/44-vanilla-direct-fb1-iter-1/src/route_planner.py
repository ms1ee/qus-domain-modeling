"""Route planning service.

Combines the subway network, the path search and the fare calculation into a
single query operation that returns a :class:`RouteResult`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from data_manager import SubwayNetwork
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import MODES, PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


@dataclass
class RouteResult:
    """Result of a route query.

    Attributes:
        start: Official name of the starting station.
        end: Official name of the ending station.
        mode: Path query mode used.
        max_transfers: Transfer limit used (None means unlimited).
        preferred_lines: Preferred lines used for the query.
        stations: Station names in travel order.
        edges: Edges traversed, one fewer than stations.
        distance_m: Total travel distance in meters.
        transfer_count: Number of transfers.
        transfers: Transfer details, each a dict with station, from_line, to_line.
        lines: Unique lines involved, in travel order.
        fare: Fare in yuan.
        estimated_minutes: Estimated travel time in minutes.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    edges: List[Edge]
    distance_m: int
    transfer_count: int
    transfers: List[Dict[str, str]]
    lines: List[str]
    fare: int
    estimated_minutes: float

    @property
    def distance_km(self) -> float:
        """Total travel distance in kilometers."""
        return self.distance_m / 1000.0


def _collect_transfers(names: List[str], edges: List[Edge]) -> List[Dict[str, str]]:
    transfers: List[Dict[str, str]] = []
    for index in range(len(edges) - 1):
        if edges[index].line != edges[index + 1].line:
            transfers.append(
                {
                    "station": names[index + 1],
                    "from_line": edges[index].line,
                    "to_line": edges[index + 1].line,
                }
            )
    return transfers


def _ordered_unique(items: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(items))


def plan_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    mode: str = "shortest_distance",
    max_transfers: Optional[int] = None,
    preferred_lines: Optional[List[str]] = None,
) -> RouteResult:
    """Compute the route, fare and summary between two stations.

    Args:
        network: Loaded subway network.
        start: Starting station name (standardized internally).
        end: Ending station name (standardized internally).
        mode: One of ``shortest_distance``, ``least_transfer``, ``comprehensive``.
        max_transfers: Optional maximum number of transfers.
        preferred_lines: Optional list of preferred line names.

    Raises:
        RouteError: If a station is unknown, the stations are identical, the
            configuration is invalid, or no route satisfies the constraints.
    """
    start_name = network.resolve_station(start)
    if start_name is None:
        raise RouteError(f"Starting station '{start}' does not exist, please check the station name")
    end_name = network.resolve_station(end)
    if end_name is None:
        raise RouteError(f"Ending station '{end}' does not exist, please check the station name")
    if start_name == end_name:
        raise RouteError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(
            mode=mode,
            max_transfers=max_transfers,
            preferred_lines=preferred_lines or [],
        )
    except ValueError as exc:
        raise RouteError(str(exc)) from exc

    source_number = network.number_of(start_name)
    target_number = network.number_of(end_name)
    search = ShortestPath(network.graph, source_number, config)
    if not search.has_path_to(target_number):
        if max_transfers is not None:
            raise RouteError(
                f"No route found from '{start_name}' to '{end_name}' within {max_transfers} transfer(s)"
            )
        raise RouteError(f"No route found from '{start_name}' to '{end_name}'")

    node_numbers, edges = search.path_with_edges(target_number)
    stations = [network.name_of(n) for n in node_numbers]
    distance = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target_number)
    transfers = _collect_transfers(stations, edges)
    lines = _ordered_unique(edge.line for edge in edges)
    fare = Sum_money(distance)
    estimated = calculate_estimated_time(distance, transfer_count)

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=mode,
        max_transfers=max_transfers,
        preferred_lines=list(preferred_lines or []),
        stations=stations,
        edges=edges,
        distance_m=distance,
        transfer_count=transfer_count,
        transfers=transfers,
        lines=lines,
        fare=fare,
        estimated_minutes=estimated,
    )
