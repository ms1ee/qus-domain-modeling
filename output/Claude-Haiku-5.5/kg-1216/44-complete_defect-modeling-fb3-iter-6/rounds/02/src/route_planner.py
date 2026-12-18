"""Route planning: combines the network, shortest path search, fare and summary data."""

from __future__ import annotations

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base class for route planning failures."""


class StationNotFoundError(RouteError):
    """A station name is not part of the official network."""


class NoPathError(RouteError):
    """No path exists between the two stations under the given constraints."""


class FareCalculationError(RouteError):
    """The fare or time estimate could not be computed."""


@dataclass
class TransferInfo:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A run of consecutive stations served by the same line."""

    line: str
    start: str
    end: str
    stop_count: int  # number of edges (rides between adjacent stations) in the segment


@dataclass
class Route:
    """Complete result of a path query."""

    start: str
    end: str
    mode: str
    max_transfers: int | None
    preferred_lines: list[str]
    stations: list[str]
    edges: list[Edge] = field(repr=False)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    transfers: list[TransferInfo] = field(default_factory=list)
    segments: list[LineSegment] = field(default_factory=list)
    involved_lines: list[str] = field(default_factory=list)
    fare: int = 0
    estimated_time_minutes: float = 0.0

    @property
    def total_distance_km(self) -> float:
        return self.total_distance_m / 1000.0


def resolve_station_name(network: SubwayNetwork, raw: str | None) -> str | None:
    """Standardize a user-supplied station name against the official names.

    Accepts surrounding whitespace and an optional trailing '站'. Returns the
    official name, or None when the station does not exist.
    """
    name = (raw or "").strip()
    if name in network.station_to_number:
        return name
    if name.endswith("站") and name[:-1] in network.station_to_number:
        return name[:-1]
    return None


def _analyse_path(stations: list[str], edges: list[Edge]):
    """Derive transfers, line segments and the ordered list of involved lines."""
    transfers: list[TransferInfo] = []
    segments: list[LineSegment] = []
    lines: list[str] = []
    if not edges:
        return transfers, segments, lines

    current_line = edges[0].line
    segment_start = stations[0]
    segment_stops = 0
    lines.append(current_line)

    for index, edge in enumerate(edges):
        if index > 0 and edge.line != edges[index - 1].line:
            transfer_station = stations[index]
            transfers.append(TransferInfo(transfer_station, edges[index - 1].line, edge.line))
            segments.append(LineSegment(current_line, segment_start, transfer_station, segment_stops))
            current_line = edge.line
            segment_start = transfer_station
            segment_stops = 0
            if edge.line not in lines:
                lines.append(edge.line)
        segment_stops += 1

    segments.append(LineSegment(current_line, segment_start, stations[-1], segment_stops))
    return transfers, segments, lines


def plan_route(network: SubwayNetwork, start_name: str, end_name: str,
               config: PathfindingConfig | None = None) -> Route:
    """Plan the route between two stations and compute its summary.

    Raises:
        StationNotFoundError: a station name does not exist.
        ValueError: start and end are the same station.
        NoPathError: no path satisfies the constraints.
        FareCalculationError: fare or time estimation failed.
        RouteError: any other path calculation failure.
    """
    config = config if config is not None else PathfindingConfig()

    start = resolve_station_name(network, start_name)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{(start_name or '').strip()}' does not exist, "
            "please check the station name"
        )
    end = resolve_station_name(network, end_name)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{(end_name or '').strip()}' does not exist, "
            "please check the station name"
        )
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")

    try:
        source_no = network.station_to_number[start]
        target_no = network.station_to_number[end]
        sp = ShortestPath(network.graph, source_no, config)
        if not sp.has_path(target_no):
            raise NoPathError(
                f"No route found from '{start}' to '{end}' under the current settings "
                "(check --max_transfers)"
            )
        node_ids, edges = sp.path_with_edges(target_no)
    except RouteError:
        raise
    except Exception as exc:
        raise RouteError(f"path calculation failed: {exc}") from exc

    stations = [network.number_to_name[node] for node in node_ids]
    transfers, segments, lines = _analyse_path(stations, edges)
    total_distance = sum(edge.weight for edge in edges)

    try:
        fare = Sum_money(total_distance)
        estimated = calculate_estimated_time(total_distance, len(transfers))
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    return Route(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        total_distance_m=float(total_distance),
        transfer_count=len(transfers),
        transfers=transfers,
        segments=segments,
        involved_lines=lines,
        fare=fare,
        estimated_time_minutes=estimated,
    )
