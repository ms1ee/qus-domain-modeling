"""Route planning: combines path search, transfer analysis and fare calculation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from network import SubwayNetwork
from pathfinding import (
    MODE_COMPREHENSIVE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)


class RouteError(Exception):
    """Raised when a route cannot be planned, priced or validated."""


@dataclass
class TransferInfo:
    """A line change at a station."""

    station_name: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A run of consecutive stops on the same line."""

    line: str
    start_station: str
    end_station: str
    station_names: List[str]
    distance_m: float


@dataclass
class RouteResult:
    """The complete result of a route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    station_names: List[str]
    total_distance_m: float
    fare: int
    transfer_count: int
    estimated_time_min: float
    transfers: List[TransferInfo] = field(default_factory=list)
    segments: List[LineSegment] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)

    @property
    def total_distance_km(self) -> float:
        return self.total_distance_m / 1000.0


def _find_transfers(names: List[str], edges: List[Edge]) -> List[TransferInfo]:
    """Identify every station where the line changes along the path."""
    transfers: List[TransferInfo] = []
    for index in range(len(edges) - 1):
        if edges[index].line != edges[index + 1].line:
            transfers.append(TransferInfo(
                station_name=names[index + 1],
                from_line=edges[index].line,
                to_line=edges[index + 1].line,
            ))
    return transfers


def _build_segments(names: List[str], edges: List[Edge]) -> List[LineSegment]:
    """Group consecutive edges by line into segments."""
    segments: List[LineSegment] = []
    start_index = 0
    for index, edge in enumerate(edges):
        is_last = index == len(edges) - 1
        if is_last or edges[index + 1].line != edge.line:
            run = edges[start_index:index + 1]
            segments.append(LineSegment(
                line=edge.line,
                start_station=names[start_index],
                end_station=names[index + 1],
                station_names=names[start_index:index + 2],
                distance_m=float(sum(e.weight for e in run)),
            ))
            start_index = index + 1
    return segments


def plan_route(network: SubwayNetwork, start_name: str, end_name: str,
               mode: str = MODE_COMPREHENSIVE, max_transfers: Optional[int] = None,
               line_preference: Optional[str] = None) -> RouteResult:
    """Plan a route between two stations and compute its fare.

    Raises:
        RouteError: On invalid input, unreachable destinations, or
            calculation failures.
    """
    if mode not in VALID_MODES:
        raise RouteError(f"unsupported mode '{mode}'")

    start = network.canonical_name(start_name)
    if start is None:
        raise RouteError(
            f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.canonical_name(end_name)
    if end is None:
        raise RouteError(
            f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    preferred = [line_preference] if line_preference else []
    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                                   preferred_lines=preferred)
        source_number = network.number_of(start)
        target_number = network.number_of(end)
        search = ShortestPath(network.graph, source_number, config)
        if not search.has_path_to(target_number):
            if max_transfers is not None:
                raise RouteError(
                    f"No route found from '{start}' to '{end}' within {max_transfers} transfer(s)")
            raise RouteError(f"No route found from '{start}' to '{end}'")
        numbers, edges = search.path_with_edges(target_number)
    except RouteError:
        raise
    except (ValueError, KeyError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    names = [network.name_of(number) for number in numbers]
    transfers = _find_transfers(names, edges)
    segments = _build_segments(names, edges)
    distance = float(sum(edge.weight for edge in edges))

    try:
        fare = Sum_money(distance)
        estimated = calculate_estimated_time(distance, len(transfers))
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return RouteResult(
        start_station=start,
        end_station=end,
        mode=mode,
        max_transfers=max_transfers,
        line_preference=line_preference,
        station_names=names,
        total_distance_m=distance,
        fare=fare,
        transfer_count=len(transfers),
        estimated_time_min=estimated,
        transfers=transfers,
        segments=segments,
        lines=lines,
    )
