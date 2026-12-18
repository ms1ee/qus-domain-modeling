"""Route planning service combining path search, fare and time estimation."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class PathNotFoundError(Exception):
    """Raised when no route satisfies the query constraints."""


class FareCalculationError(Exception):
    """Raised when the fare of a computed route cannot be calculated."""


@dataclass
class RouteResult:
    """Complete result of a route query.

    Attributes:
        start_station: Official name of the starting station.
        end_station: Official name of the ending station.
        mode: Path query mode used.
        max_transfers: Transfer limit used (or None).
        preferred_lines: Preferred lines used (may be empty).
        stations: Station names in travel order (start -> end).
        leg_lines: Line of each leg (one per travelled edge).
        leg_distances: Distance (meters) of each leg.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        transfers: Transfer details, dicts with station, from_line, to_line.
        lines: Unique line names in order of use.
        estimated_time_min: Estimated travel time in minutes.
    """

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    leg_lines: List[str]
    leg_distances: List[int]
    distance_m: int
    fare: int
    transfer_count: int
    transfers: List[dict] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    estimated_time_min: float = 0.0


def plan_route(network, start_name, end_name, config=None):
    """Compute the optimal route between two official station names.

    Args:
        network: A SubwayNetwork instance.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: PathfindingConfig (defaults to shortest distance).

    Returns:
        A RouteResult.

    Raises:
        ValueError: If start and end are the same station.
        PathNotFoundError: If no route exists under the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    config = config if config is not None else PathfindingConfig()
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")

    start = network.station_number(start_name)
    end = network.station_number(end_name)

    try:
        search = ShortestPath(network.graph, start, config)
    except ValueError as exc:
        raise PathNotFoundError(str(exc)) from exc
    if not search.has_path_to(end):
        if config.max_transfers is not None:
            raise PathNotFoundError(
                f"No route from '{start_name}' to '{end_name}' within "
                f"{config.max_transfers} transfer(s)"
            )
        raise PathNotFoundError(f"No route from '{start_name}' to '{end_name}'")

    # Backtracking yields end -> start; reverse to travel order.
    numbers, edges = search.path_with_edges(end)
    numbers.reverse()
    edges.reverse()

    stations = [network.station_name(n) for n in numbers]
    leg_lines = [edge.line for edge in edges]
    leg_distances = [int(edge.weight) for edge in edges]
    distance = sum(leg_distances)
    transfer_count = search.get_transfer_count(end)

    transfers = []
    for index in range(1, len(edges)):
        if edges[index].line != edges[index - 1].line:
            transfers.append({
                "station": stations[index],
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
            })

    lines = []
    for line in leg_lines:
        if line not in lines:
            lines.append(line)

    try:
        fare = Sum_money(distance)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    estimated_time = calculate_estimated_time(distance, transfer_count)

    return RouteResult(
        start_station=start_name,
        end_station=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        leg_lines=leg_lines,
        leg_distances=leg_distances,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        transfers=transfers,
        lines=lines,
        estimated_time_min=estimated_time,
    )
