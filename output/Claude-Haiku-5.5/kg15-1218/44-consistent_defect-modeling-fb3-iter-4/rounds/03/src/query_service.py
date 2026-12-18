"""Route query orchestration: Dijkstra search, transfer analysis, fare and time estimate."""

import datetime
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from network import UnknownStationError
from pathfinding import PathfindingConfig, ShortestPath


class RouteNotFoundError(Exception):
    """Raised when no route exists between two stations under the given constraints."""


@dataclass
class SegmentInfo:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    station_count: int
    distance_meters: float


@dataclass
class TransferInfo:
    """A transfer between two lines at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: object          # int or None
    line_preference: object        # str or None
    timestamp: datetime.datetime
    stations: list = field(default_factory=list)     # station names, start -> end
    segments: list = field(default_factory=list)     # SegmentInfo list
    transfers: list = field(default_factory=list)    # TransferInfo list
    lines: list = field(default_factory=list)        # line names involved, in order
    total_distance_meters: float = 0.0
    transfer_count: int = 0
    fare_yuan: int = 0
    estimated_time_minutes: float = 0.0


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    if not edges:
        return segments
    start_index = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start_index].line:
            chunk = edges[start_index:i]
            segments.append(SegmentInfo(
                line=chunk[0].line,
                start=names[start_index],
                end=names[i],
                station_count=i - start_index + 1,
                distance_meters=sum(e.distance for e in chunk),
            ))
            start_index = i
    return segments


def _build_transfers(names, edges):
    """Identify stations where the line changes along the path."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(TransferInfo(
                station=names[i],
                from_line=edges[i - 1].line,
                to_line=edges[i].line,
            ))
    return transfers


def query_route(network, start_name, end_name, config=None, line_preference=None):
    """Compute the optimal route between two official station names.

    Args:
        network: A SubwayNetwork instance.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: PathfindingConfig (defaults to shortest distance).
        line_preference: Original line preference string, stored for reporting.

    Returns:
        RouteResult (stations and edges are in travel order, start -> end).

    Raises:
        UnknownStationError: If a station is not in the network.
        ValueError: If start and end are the same station.
        RouteNotFoundError: If no route satisfies the constraints.
    """
    config = config or PathfindingConfig()
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")
    start_no = network.station_number(start_name)
    end_no = network.station_number(end_name)
    if start_no is None:
        raise UnknownStationError(start_name)
    if end_no is None:
        raise UnknownStationError(end_name)

    search = ShortestPath(network.graph, start_no, config)
    if not search.has_path_to(end_no):
        raise RouteNotFoundError(
            f"No route found from '{start_name}' to '{end_name}' under the given constraints")

    # path_with_edges returns target -> source; convert to travel order.
    numbers, edges = search.path_with_edges(end_no)
    numbers.reverse()
    edges.reverse()
    names = [network.name_of(n) for n in numbers]
    distance = float(sum(e.distance for e in edges))
    transfers = _build_transfers(names, edges)
    transfer_count = len(transfers)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteResult(
        start_station=start_name,
        end_station=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=line_preference,
        timestamp=datetime.datetime.now(),
        stations=names,
        segments=_build_segments(names, edges),
        transfers=transfers,
        lines=lines,
        total_distance_meters=distance,
        transfer_count=transfer_count,
        fare_yuan=Sum_money(distance),
        estimated_time_minutes=calculate_estimated_time(distance, transfer_count),
    )
