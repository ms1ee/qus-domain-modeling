"""Route assembly: converts a shortest-path result into a passenger-facing route."""

from dataclasses import dataclass
from typing import List

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge


@dataclass
class Segment:
    """A run of consecutive stations travelled on one line.

    Attributes:
        line: line name.
        start: first station of the run.
        end: last station of the run.
        hops: number of edges (stop-to-stop rides) in the run.
        distance_m: total distance of the run in meters.
    """

    line: str
    start: str
    end: str
    hops: int
    distance_m: float


@dataclass
class Transfer:
    """A line change at an interchange station.

    Attributes:
        station: name of the interchange station.
        station_index: position of the station in the route's station sequence.
        from_line: line arrived on.
        to_line: line departed on.
    """

    station: str
    station_index: int
    from_line: str
    to_line: str


@dataclass
class Route:
    """A complete passenger route with fare and summary information."""

    origin: str
    destination: str
    mode: str
    stations: List[str]
    segments: List[Segment]
    transfers: List[Transfer]
    involved_lines: List[str]
    total_distance_m: float
    transfer_count: int
    fare_yuan: int
    estimated_time_min: float

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance_m / 1000.0


def build_route(network, nodes: List[int], edges: List[Edge], mode: str) -> Route:
    """Assemble a Route from the station numbers and edges of a shortest path.

    Args:
        network: the SubwayNetwork providing station names.
        nodes: station numbers from origin to destination.
        edges: edges traversed, in order (len(nodes) - 1 items).
        mode: the query mode used.

    Returns:
        The populated Route, including fare and estimated time.

    Raises:
        ValueError: if the nodes and edges do not form a valid path.
    """
    if not nodes or len(nodes) != len(edges) + 1:
        raise ValueError("Path nodes and edges are inconsistent")

    names = [network.name_of(n) for n in nodes]

    segments: List[Segment] = []
    for i, edge in enumerate(edges):
        if segments and segments[-1].line == edge.line:
            current = segments[-1]
            current.end = names[i + 1]
            current.hops += 1
            current.distance_m += float(edge.weight)
        else:
            segments.append(
                Segment(edge.line, names[i], names[i + 1], 1, float(edge.weight))
            )

    transfers: List[Transfer] = []
    for idx in range(1, len(segments)):
        previous = segments[idx - 1]
        current = segments[idx]
        station_index = sum(seg.hops for seg in segments[:idx])
        transfers.append(
            Transfer(current.start, station_index, previous.line, current.line)
        )

    involved: List[str] = []
    for segment in segments:
        if segment.line not in involved:
            involved.append(segment.line)

    total = float(sum(edge.weight for edge in edges))
    transfer_count = len(transfers)
    fare = Sum_money(total)
    estimated = calculate_estimated_time(total, transfer_count)

    return Route(
        origin=names[0],
        destination=names[-1],
        mode=mode,
        stations=names,
        segments=segments,
        transfers=transfers,
        involved_lines=involved,
        total_distance_m=total,
        transfer_count=transfer_count,
        fare_yuan=fare,
        estimated_time_min=estimated,
    )
