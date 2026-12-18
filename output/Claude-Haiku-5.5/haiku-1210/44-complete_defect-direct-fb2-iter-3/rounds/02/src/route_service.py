"""Route query service combining path search, fares, and summaries.

``compute_route`` is the single entry point used by the CLI. It validates the
station numbers, runs the shortest-path search, groups the path into line
segments, detects transfer stations, and computes fare and travel time.
"""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route cannot be computed or priced."""


@dataclass
class RouteSegment:
    """A maximal run of consecutive stations served by one line."""

    line: str
    stations: list = field(default_factory=list)
    distance_m: int = 0


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    config: PathfindingConfig
    stations: list
    segments: list
    transfers: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float

    @property
    def lines(self):
        """Ordered list of unique line names used by the route."""
        ordered = []
        for seg in self.segments:
            if seg.line not in ordered:
                ordered.append(seg.line)
        return ordered

    @property
    def distance_km(self):
        """Total distance in kilometres rounded to two decimals."""
        return round(self.distance_m / 1000.0, 2)

    def summary(self):
        """Return the key figures of the route as a dictionary."""
        return {
            "total_distance_km": self.distance_km,
            "fare": self.fare,
            "transfers": self.transfer_count,
            "estimated_time_min": self.estimated_time_min,
        }


def compute_route(network, start, end, config=None):
    """Compute the route between two stations.

    Args:
        network: A ``SubwayNetwork`` instance.
        start: Canonical starting station name.
        end: Canonical ending station name.
        config: Optional ``PathfindingConfig``.

    Returns:
        RouteResult: The computed route.

    Raises:
        RouteError: If the stations are identical, no route satisfies the
            constraints, or the fare cannot be calculated.
    """
    config = config if config is not None else PathfindingConfig()
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    src_num = network.station_to_number.get(start)
    dst_num = network.station_to_number.get(end)
    if src_num is None or dst_num is None:
        raise RouteError("Unknown station in query")

    try:
        search = ShortestPath(network.graph, src_num, config)
    except ValueError as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(dst_num):
        raise RouteError(
            f"No route found from '{start}' to '{end}' under the given constraints"
        )

    numbers, edges = search.path_with_edges(dst_num)
    if not edges:
        raise RouteError(f"No route found from '{start}' to '{end}'")
    names = [network.number_to_station[n] for n in numbers]
    distance_m = sum(e.distance for e in edges)
    transfer_count = search.get_transfer_count(dst_num)

    # Group the path into line segments.
    segments = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(RouteSegment(edge.line, [names[i]], 0))
        segments[-1].stations.append(names[i + 1])
        segments[-1].distance_m += edge.distance

    # Detect transfer stations (line changes between consecutive edges).
    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append(
                {
                    "station": names[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                }
            )

    try:
        fare = Sum_money(distance_m)
        estimated = calculate_estimated_time(distance_m, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start,
        end=end,
        config=config,
        stations=names,
        segments=segments,
        transfers=transfers,
        distance_m=distance_m,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
    )
