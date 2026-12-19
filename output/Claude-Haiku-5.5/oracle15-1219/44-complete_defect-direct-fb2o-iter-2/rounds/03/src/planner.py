"""Route planning: combines path search, line segmentation and fare calculation."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class NoRouteError(ValueError):
    """Raised when no path satisfies the query constraints."""


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    preferred_lines: list = field(default_factory=list)
    stations: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    transfer_stations: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_time_min: float = 0.0


def _build_segments(stations, edges):
    """Group consecutive edges that share a line into segments."""
    segments = []
    for i, edge in enumerate(edges):
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = stations[i + 1]
            seg["distance"] += edge.distance
            seg["hops"] += 1
        else:
            segments.append({
                "line": edge.line,
                "start": stations[i],
                "end": stations[i + 1],
                "distance": edge.distance,
                "hops": 1,
            })
    return segments


def _build_transfers(segments):
    """Identify transfer stations between consecutive line segments."""
    transfers = []
    for i in range(len(segments) - 1):
        transfers.append({
            "station": segments[i]["end"],
            "from_line": segments[i]["line"],
            "to_line": segments[i + 1]["line"],
        })
    return transfers


def plan_route(network, start_name, end_name, config=None):
    """Plan the route between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Starting station name (user input, resolved here).
        end_name: Ending station name (user input, resolved here).
        config: Optional PathfindingConfig.

    Returns:
        RouteResult: The computed route with fare and summary information.

    Raises:
        ValueError: If a station does not exist or start equals end.
        NoRouteError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()

    start = network.resolve_station(start_name)
    if start is None:
        raise ValueError(
            f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.resolve_station(end_name)
    if end is None:
        raise ValueError(
            f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    path_search = ShortestPath(network.graph, network.number_of(start), config)
    target = network.number_of(end)
    if not path_search.has_path(target):
        raise NoRouteError(
            f"No route found from '{start}' to '{end}' under the current constraints")

    numbers, edges = path_search.path_with_edges(target)
    stations = [network.name_of(n) for n in numbers]
    segments = _build_segments(stations, edges)
    transfer_stations = _build_transfers(segments)
    transfer_count = path_search.get_transfer_count(target)

    distance = sum(edge.distance for edge in edges)
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        segments=segments,
        transfer_stations=transfer_stations,
        lines=lines,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
    )
