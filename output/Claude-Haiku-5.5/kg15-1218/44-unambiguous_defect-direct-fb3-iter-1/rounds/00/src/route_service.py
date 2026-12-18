"""Route planning service that combines the network, path search and fare.

``plan_route`` validates the user's station names, runs the shortest-path
search and returns a ``RouteResult`` containing the path, transfers, fare and
estimated time.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base class for errors raised while planning a route."""


class StationNotFoundError(RouteError):
    """Raised when a station name does not match any station in the network."""

    def __init__(self, role, name, suggestions=None):
        self.role = role
        self.name = name
        self.suggestions = list(suggestions or [])
        message = f"{role} station '{name}' does not exist, please check the station name"
        if self.suggestions:
            message += f" (did you mean: {', '.join(self.suggestions)}?)"
        super().__init__(message)


class SameStationError(RouteError):
    """Raised when the starting and ending stations are the same."""


class PathNotFoundError(RouteError):
    """Raised when no route satisfies the query constraints."""


@dataclass
class RouteResult:
    """Outcome of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    stations: List[str]
    edges: list
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time_min: float
    transfers: List[Dict[str, str]]
    segments: List[Dict]
    lines: List[str]

    @property
    def distance_km(self):
        """Total distance in kilometers, rounded to two decimals."""
        return round(self.distance_m / 1000.0, 2)


def resolve_station_name(network, name, role="Starting"):
    """Return the official station name or raise ``StationNotFoundError``."""
    canonical = network.resolve_station(name)
    if canonical is None:
        raise StationNotFoundError(role, name, network.suggest_stations(name))
    return canonical


def _split_segments(stations, edges):
    """Group consecutive rides on the same line into segments and transfers.

    Returns:
        (segments, transfers) where segments is a list of dictionaries with
        keys line, from, to, stations, station_count, distance_m, and
        transfers is a list of dictionaries with keys station, from_line,
        to_line.
    """
    segments = []
    transfers = []
    if not edges:
        return segments, transfers

    seg_start = 0
    for index in range(1, len(edges) + 1):
        if index == len(edges) or edges[index].line != edges[seg_start].line:
            seg_edges = edges[seg_start:index]
            seg_stations = stations[seg_start:index + 1]
            segments.append(
                {
                    "line": seg_edges[0].line,
                    "from": stations[seg_start],
                    "to": stations[index],
                    "stations": seg_stations,
                    "station_count": len(seg_stations),
                    "distance_m": sum(edge.distance for edge in seg_edges),
                }
            )
            if index < len(edges):
                transfers.append(
                    {
                        "station": stations[index],
                        "from_line": seg_edges[-1].line,
                        "to_line": edges[index].line,
                    }
                )
            seg_start = index
    return segments, transfers


def plan_route(network, start, end, config=None):
    """Plan the route between two stations and compute the fare.

    Args:
        network: a ``SubwayNetwork`` instance.
        start: starting station name (user input, normalized here).
        end: ending station name (user input, normalized here).
        config: ``PathfindingConfig``; defaults to shortest-distance mode.

    Returns:
        A ``RouteResult``.

    Raises:
        StationNotFoundError, SameStationError, PathNotFoundError, RouteError.
    """
    config = config if config is not None else PathfindingConfig()
    start_name = resolve_station_name(network, start, "Starting")
    end_name = resolve_station_name(network, end, "Ending")
    if start_name == end_name:
        raise SameStationError("Starting station cannot be the same as the ending station")

    source = network.station_to_number[start_name]
    target = network.station_to_number[end_name]
    try:
        search = ShortestPath(network.graph, source, config)
    except (ValueError, KeyError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(target):
        if config.max_transfers is not None:
            raise PathNotFoundError(
                f"No route from '{start_name}' to '{end_name}' "
                f"within {config.max_transfers} transfer(s)"
            )
        raise PathNotFoundError(f"No route from '{start_name}' to '{end_name}'")

    numbers, edges = search.path_with_edges(target)
    stations = [network.number_to_station[number] for number in numbers]
    distance_m = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target)
    segments, transfers = _split_segments(stations, edges)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    try:
        fare = Sum_money(distance_m)
        estimated = calculate_estimated_time(distance_m, transfer_count)
    except ValueError as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        distance_m=distance_m,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
        transfers=transfers,
        segments=segments,
        lines=lines,
    )
