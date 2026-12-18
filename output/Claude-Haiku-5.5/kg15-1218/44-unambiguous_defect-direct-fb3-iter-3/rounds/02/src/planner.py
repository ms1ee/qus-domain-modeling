"""Route planning service.

Combines the pathfinding algorithm with the fare calculator and the time
estimator to produce a complete RouteResult for a query.
"""

from fare_calculator import Sum_money, calculate_estimated_time, get_fare_tier
from pathfinding import PathfindingConfig, ShortestPath


class PathNotFoundError(Exception):
    """Raised when no path satisfies the query constraints."""


def _find_transfers(stations, edges):
    """Return transfer records: station name and the lines before/after it."""
    transfers = []
    for i in range(1, len(edges)):
        previous_line = edges[i - 1].line
        next_line = edges[i].line
        if previous_line != next_line:
            transfers.append({
                "station": stations[i],
                "from_line": previous_line,
                "to_line": next_line,
            })
    return transfers


def _build_segments(stations, edges):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            seg_edges = edges[start:i]
            seg_stations = stations[start:i + 1]
            segments.append({
                "line": seg_edges[0].line,
                "start": seg_stations[0],
                "end": seg_stations[-1],
                "stations": list(seg_stations),
                "stop_count": len(seg_stations) - 1,
                "distance_m": sum(e.distance for e in seg_edges),
            })
            start = i
    return segments


class RouteResult:
    """Complete result of a route query.

    Attributes:
        start, end: Official station names.
        mode: Query mode used.
        max_transfers: Transfer limit used (None = unlimited).
        line_preference: List of preferred lines used.
        stations: Ordered list of station names on the path.
        edges: Ordered list of Edge objects on the path.
        distance_m / distance_km: Total distance.
        transfers: List of transfer records.
        transfer_count: Number of transfers.
        lines: Unique list of line names involved, in travel order.
        segments: List of per-line segments.
        fare: Fare in yuan.
        fare_tier: Description of the fare tier.
        estimated_time: Estimated travel time in minutes.
    """

    def __init__(self, start, end, config, stations, edges):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.line_preference = list(config.preferred_lines)
        self.stations = list(stations)
        self.edges = list(edges)

        self.distance_m = sum(e.distance for e in self.edges)
        self.distance_km = self.distance_m / 1000.0
        self.transfers = _find_transfers(self.stations, self.edges)
        self.transfer_count = len(self.transfers)
        self.segments = _build_segments(self.stations, self.edges)
        self.lines = list(dict.fromkeys(seg["line"] for seg in self.segments))
        self.fare = Sum_money(self.distance_m)
        self.fare_tier = get_fare_tier(self.distance_m)
        self.estimated_time = calculate_estimated_time(self.distance_m, self.transfer_count)


def plan_route(network, start_name, end_name, config=None):
    """Plan the optimal route between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Starting station name (matched loosely).
        end_name: Ending station name (matched loosely).
        config: Optional PathfindingConfig.

    Returns:
        RouteResult

    Raises:
        ValueError: If a station does not exist or start equals end.
        PathNotFoundError: If no path satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    start = network.resolve_station(start_name)
    if start is None:
        raise ValueError(f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.resolve_station(end_name)
    if end is None:
        raise ValueError(f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    source_number = network.station_to_number[start]
    target_number = network.station_to_number[end]
    search = ShortestPath(network.graph, source_number, config)
    if not search.has_path_to(target_number):
        hint = ""
        if config.max_transfers is not None:
            hint = f" within {config.max_transfers} transfer(s)"
        raise PathNotFoundError(f"no route found from '{start}' to '{end}'{hint}")

    numbers, edges = search.path_with_edges(target_number)
    names = [network.number_to_station[n] for n in numbers]
    return RouteResult(start, end, config, names, edges)
