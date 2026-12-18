"""Route construction: runs shortest path search and assembles a complete Route.

A Route bundles the station sequence, line segments, transfers, distance,
fare and estimated time for one origin-destination query.
"""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route cannot be computed or priced for a query."""


@dataclass
class Segment:
    """A contiguous run of stations travelled on a single line."""

    line: str
    start_station: str
    end_station: str
    distance_meters: float
    station_count: int


@dataclass
class Transfer:
    """A line change at a station, with the lines involved."""

    station_name: str
    involved_lines: list = field(default_factory=list)


@dataclass
class Route:
    """Complete result of a path query."""

    start_station: str
    end_station: str
    station_sequence: list
    total_distance_meters: float
    transfer_count: int
    estimated_time_minutes: float
    fare_yuan: int
    lines: list
    segments: list
    transfers: list

    @property
    def total_distance_km(self):
        """Total distance expressed in kilometers."""
        return self.total_distance_meters / 1000.0


def _build_segments(names, edges):
    """Group consecutive edges operated by the same line into segments."""
    segments = []
    for idx, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(edge.line, names[idx], names[idx + 1], edge.distance, 2))
        else:
            last = segments[-1]
            last.end_station = names[idx + 1]
            last.distance_meters += edge.distance
            last.station_count += 1
    return segments


def _build_transfers(segments):
    """Create a Transfer for every boundary between two consecutive segments."""
    transfers = []
    for prev, nxt in zip(segments, segments[1:]):
        transfers.append(Transfer(prev.end_station, [prev.line, nxt.line]))
    return transfers


def find_route(network, start_name, end_name, config=None):
    """Compute the optimal route between two stations.

    Args:
        network: SubwayNetwork providing the graph and name resolution.
        start_name: Starting station name (case-insensitive match allowed).
        end_name: Ending station name.
        config: Optional PathfindingConfig.

    Returns:
        Route: The computed route.

    Raises:
        RouteError: If a station does not exist, the stations are identical,
            no route satisfies the constraints, or fare calculation fails.
    """
    config = config if config is not None else PathfindingConfig()

    start = network.resolve_station(start_name)
    if start is None:
        raise RouteError("Starting station '%s' does not exist, please check the station name" % start_name)
    end = network.resolve_station(end_name)
    if end is None:
        raise RouteError("Ending station '%s' does not exist, please check the station name" % end_name)
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    try:
        searcher = ShortestPath(network.graph, network.station_to_number[start], config)
        target = network.station_to_number[end]
        if not searcher.has_path_to(target):
            raise RouteError("No route found from '%s' to '%s' under the current settings" % (start, end))
        numbers, edges = searcher.path_with_edges(target)
    except (ValueError, KeyError, IndexError) as exc:
        raise RouteError("Path calculation failed: %s" % exc)

    names = [network.number_to_name[n] for n in numbers]
    segments = _build_segments(names, edges)
    transfers = _build_transfers(segments)
    total_distance = float(sum(edge.distance for edge in edges))
    transfer_count = len(transfers)

    try:
        fare = Sum_money(total_distance)
    except ValueError as exc:
        raise RouteError("Fare calculation failed: %s" % exc)

    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    return Route(
        start_station=start,
        end_station=end,
        station_sequence=names,
        total_distance_meters=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        fare_yuan=fare,
        lines=lines,
        segments=segments,
        transfers=transfers,
    )
