"""Route query service: combines the network, path search and fare calculation."""

from dataclasses import dataclass, field

from .fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
from .pathfinding import NoPathError, PathfindingConfig, ShortestPath


@dataclass
class RouteResult:
    """Result of a single route query.

    Attributes:
        start: Starting station name.
        end: Ending station name.
        mode: Query mode used.
        stations: Ordered station names from start to end.
        edges: Ordered ``Edge`` objects of the path.
        total_distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_min: Estimated travel time in minutes.
        segments: List of dicts ``{"line": str, "stations": [str, ...]}``.
        transfers: List of dicts describing each transfer station.
        lines: Unique line names involved, in travel order.
    """

    start: str
    end: str
    mode: str
    stations: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    total_distance_m: float = 0.0
    fare: int = 0
    transfer_count: int = 0
    estimated_time_min: float = 0.0
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)


def _compute_fare(distance):
    try:
        return Sum_money(distance)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc


def _build_segments(network, stations, edges):
    """Group the path into same-line segments and collect transfer details."""
    if not edges:
        return [], []

    segments = []
    transfers = []
    current = {"line": edges[0].line, "stations": [stations[0], stations[1]]}
    for i in range(1, len(edges)):
        edge = edges[i]
        if edge.line == current["line"]:
            current["stations"].append(stations[i + 1])
        else:
            segments.append(current)
            transfer_station = stations[i]
            transfers.append({
                "station": transfer_station,
                "from_line": current["line"],
                "to_line": edge.line,
                "all_lines": network.lines_of(transfer_station),
            })
            current = {"line": edge.line, "stations": [stations[i], stations[i + 1]]}
    segments.append(current)
    return segments, transfers


def find_route(network, start_name, end_name, config=None):
    """Compute the route, fare and summary between two stations.

    Args:
        network: ``SubwayNetwork`` instance.
        start_name: Official starting station name (already validated).
        end_name: Official ending station name (already validated).
        config: Optional ``PathfindingConfig``.

    Returns:
        RouteResult: The computed route.

    Raises:
        KeyError: If a station name is unknown.
        NoPathError: If no path satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    config = (config if config is not None else PathfindingConfig()).validate()
    source = network.get_number(start_name)
    target = network.get_number(end_name)

    sp = ShortestPath(network.graph, source, config)
    numbers, edges = sp.path_with_edges(target)
    if not numbers:
        raise NoPathError(f"no path from '{start_name}' to '{end_name}'")

    total_distance = float(sum(edge.weight for edge in edges))
    transfer_count = sp.get_transfer_count(target)
    fare = _compute_fare(total_distance)
    estimated = calculate_estimated_time(total_distance, transfer_count)

    stations = [network.get_name(number) for number in numbers]
    segments, transfers = _build_segments(network, stations, edges)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        stations=stations,
        edges=edges,
        total_distance_m=total_distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
        segments=segments,
        transfers=transfers,
        lines=lines,
    )
