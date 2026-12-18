"""Route planning service: combines the network, pathfinding and fare modules."""
from dataclasses import dataclass, field
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import ShortestPath


class RouteError(ValueError):
    """Raised for invalid route requests (e.g. identical start and end)."""


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: list
    stations: list
    edges: list
    distance_m: float
    fare: int
    transfer_count: int
    estimated_time_min: float
    transfer_stations: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    segments: list = field(default_factory=list)

    @property
    def distance_km(self):
        """Total distance in kilometers."""
        return self.distance_m / 1000.0


def _find_transfers(stations, edges):
    """Return the transfer stations where the operating line changes."""
    transfers = []
    for index in range(1, len(edges)):
        previous, current = edges[index - 1], edges[index]
        if previous.line != current.line:
            transfers.append({
                "station": stations[index],
                "from_line": previous.line,
                "to_line": current.line,
            })
    return transfers


def _build_segments(stations, edges):
    """Group consecutive edges operated by the same line into segments."""
    segments = []
    start_index = 0
    for index in range(len(edges)):
        is_last = index == len(edges) - 1
        if is_last or edges[index + 1].line != edges[index].line:
            segment_edges = edges[start_index:index + 1]
            segments.append({
                "line": edges[index].line,
                "from": stations[start_index],
                "to": stations[index + 1],
                "station_count": index + 2 - start_index,
                "distance_m": sum(edge.distance for edge in segment_edges),
            })
            start_index = index + 1
    return segments


def plan_route(network, start_name, end_name, config):
    """Compute the best route between two stations and its fare.

    Args:
        network: SubwayNetwork instance.
        start_name: starting station (any accepted spelling).
        end_name: ending station (any accepted spelling).
        config: PathfindingConfig describing mode and constraints.

    Returns:
        RouteResult

    Raises:
        StationNotFoundError: if a station name is unknown.
        RouteError: if start and end are the same station.
        NoPathError: if no route satisfies the constraints.
    """
    start = network.resolve_station(start_name)
    end = network.resolve_station(end_name)
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    source_number = network.station_number(start)
    target_number = network.station_number(end)
    shortest = ShortestPath(network.graph, source_number, config)
    numbers, edges = shortest.path_with_edges(target_number)

    stations = [network.station_name(number) for number in numbers]
    distance = sum(edge.distance for edge in edges)
    transfer_stations = _find_transfers(stations, edges)
    transfer_count = len(transfer_stations)
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)
    segments = _build_segments(stations, edges)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        transfer_stations=transfer_stations,
        lines=lines,
        segments=segments,
    )
