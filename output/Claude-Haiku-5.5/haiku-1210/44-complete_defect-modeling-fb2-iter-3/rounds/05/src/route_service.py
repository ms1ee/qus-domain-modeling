"""Route planning service combining pathfinding, fare and time estimation."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, SubwayNetwork
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES,
                         PathfindingConfig, ShortestPath)


class RouteError(Exception):
    """Raised when a route cannot be planned or priced."""


@dataclass
class Query:
    """A passenger query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: int | None
    line_preference: str | None
    timestamp: str


@dataclass
class LineSegment:
    """A maximal run of consecutive stations served by one line."""

    line: str
    from_station: str
    to_station: str
    hops: int
    distance_m: float


@dataclass
class TransferInfo:
    """A transfer point between two lines."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """The complete result of a route query."""

    query: Query
    station_names: list
    edges: list = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    transfers: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    fare_yuan: int = 0
    estimated_time_min: float = 0.0

    @property
    def total_distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.total_distance_m / 1000.0


def parse_line_preference(value) -> list[str]:
    """Split a comma-separated line preference string into a list."""
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def build_segments(station_names: list, edges: list[Edge]) -> list[LineSegment]:
    """Group consecutive edges by line into segments."""
    segments: list[LineSegment] = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            run = edges[start:i]
            segments.append(LineSegment(
                line=edges[start].line,
                from_station=station_names[start],
                to_station=station_names[i],
                hops=len(run),
                distance_m=sum(e.distance for e in run),
            ))
            start = i
    return segments


def build_transfers(segments: list[LineSegment]) -> list[TransferInfo]:
    """Derive transfer points from consecutive segments."""
    transfers = []
    for prev, nxt in zip(segments, segments[1:]):
        transfers.append(TransferInfo(prev.to_station, prev.line, nxt.line))
    return transfers


def plan_route(network: SubwayNetwork, start_name, end_name,
               mode: str = MODE_SHORTEST_DISTANCE,
               max_transfers: int | None = None,
               line_preference=None) -> RouteResult:
    """Plan a route between two stations and compute fare and time.

    Args:
        network: The subway network.
        start_name: Starting station name (user input).
        end_name: Ending station name (user input).
        mode: Path query mode, one of ``VALID_MODES``.
        max_transfers: Optional maximum transfer count.
        line_preference: Optional comma-separated preferred line names.

    Returns:
        A ``RouteResult`` object.

    Raises:
        RouteError: On invalid input, missing stations, unreachable targets,
            or calculation failures.
    """
    start = network.standardize_station_name(start_name)
    if start is None:
        raise RouteError(f"Starting station '{start_name}' does not exist, "
                         "please check the station name")
    end = network.standardize_station_name(end_name)
    if end is None:
        raise RouteError(f"Ending station '{end_name}' does not exist, "
                         "please check the station name")
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")
    if mode not in VALID_MODES:
        raise RouteError(f"unsupported mode '{mode}'")
    if max_transfers is not None and max_transfers < 0:
        raise RouteError("max_transfers must be non-negative")

    preferred = parse_line_preference(line_preference)
    config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                               preferred_lines=preferred)
    try:
        source_no = network.number_of(start)
        target_no = network.number_of(end)
        shortest = ShortestPath(network.graph, source_no, config)
        nodes, edges = shortest.path_with_edges(target_no)
    except (ValueError, KeyError) as exc:
        raise RouteError(f"path calculation failed: {exc}") from exc

    if not nodes:
        raise RouteError(f"No route found between '{start}' and '{end}' "
                         "under the given constraints")

    station_names = [network.name_of(n) for n in nodes]
    segments = build_segments(station_names, edges)
    transfers = build_transfers(segments)
    transfer_count = len(transfers)
    total_distance = float(sum(e.distance for e in edges))

    try:
        fare = Sum_money(total_distance)
        estimated = calculate_estimated_time(total_distance, transfer_count)
    except ValueError as exc:
        raise RouteError(f"fare calculation failed: {exc}") from exc

    query = Query(
        start_station=start,
        end_station=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=", ".join(preferred) if preferred else None,
        timestamp=datetime.now().isoformat(timespec="seconds"),
    )
    lines: list[str] = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    return RouteResult(
        query=query,
        station_names=station_names,
        edges=edges,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        transfers=transfers,
        segments=segments,
        lines=lines,
        fare_yuan=fare,
        estimated_time_min=estimated,
    )
