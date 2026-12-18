"""Route construction: turns a station path into segments, transfers and a summary."""

from dataclasses import dataclass, field

from .fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class Segment:
    """A run of consecutive stations travelled on one line."""
    line_name: str
    start_station: str
    end_station: str
    distance: float                      # meters
    stations: list = field(default_factory=list)

    @property
    def stop_count(self):
        """Number of inter-station hops inside this segment."""
        return max(len(self.stations) - 1, 0)


@dataclass
class TransferStation:
    """A station where the traveller changes from one line to another."""
    station_name: str
    from_line: str
    to_line: str


@dataclass
class Route:
    """A complete travel route."""
    station_sequence: list
    total_distance: float                # meters
    transfer_count: int
    involved_lines: list
    segments: list
    transfers: list


@dataclass
class PathSummary:
    """Key figures extracted from a route."""
    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def build_route(network, nodes, edges):
    """Build a Route from station numbers and the edges joining them.

    Args:
        network: SubwayNetwork used to translate numbers into names.
        nodes: list of station numbers from start to end.
        edges: list of Edge objects, one per hop (len(nodes) - 1).

    Returns:
        Route
    """
    if not nodes:
        raise ValueError("path is empty")
    names = [network.name_of(n) for n in nodes]
    if len(nodes) == 1:
        return Route(names, 0.0, 0, [], [], [])
    if len(edges) != len(nodes) - 1:
        raise ValueError("inconsistent path: edge count does not match station count")

    segments = []
    transfers = []
    current = None
    for index, edge in enumerate(edges):
        if current is None or edge.line != current.line_name:
            if current is not None:
                transfers.append(TransferStation(names[index], current.line_name, edge.line))
            current = Segment(edge.line, names[index], names[index + 1], 0.0, [names[index]])
            segments.append(current)
        current.end_station = names[index + 1]
        current.distance += edge.weight
        current.stations.append(names[index + 1])

    total = sum(edge.weight for edge in edges)
    involved = []
    for segment in segments:
        if segment.line_name not in involved:
            involved.append(segment.line_name)
    return Route(names, total, len(transfers), involved, segments, transfers)


def summarize(route):
    """Compute the path summary: distance in km, fare, transfers and estimated time."""
    fare = Sum_money(route.total_distance)
    minutes = calculate_estimated_time(route.total_distance, route.transfer_count)
    return PathSummary(
        total_distance_km=round(route.total_distance / 1000.0, 3),
        total_fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(minutes, 1),
    )
