"""Route query service combining path search, fare and travel summary.

``compute_route`` is the single entry point used by the CLI. It validates
station names, runs the Dijkstra-based search and assembles a ``RouteResult``
with the station sequence, line segments, transfers, distance and fare.
"""

import dataclasses
from dataclasses import dataclass, field
from typing import List, Optional

from data_manager import SubwayNetwork
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import NoPathError, PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Raised for invalid user queries (unknown stations, same start/end, etc.)."""


@dataclass
class TransferInfo:
    """A transfer between two lines at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    stop_count: int


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: List[str]
    stations: List[str]
    edges: List[Edge]
    distance_m: int
    fare: int
    transfer_count: int
    transfers: List[TransferInfo] = field(default_factory=list)
    segments: List[LineSegment] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    estimated_minutes: float = 0.0


def compute_route(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> RouteResult:
    """Compute the optimal route between two stations.

    Raises:
        QueryError: For nonexistent stations, identical endpoints, unknown
            line preferences, or when no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()

    start = network.standardize_station(start_name)
    if start is None:
        raise QueryError(
            f"Starting station '{start_name.strip()}' does not exist, please check the station name"
        )
    end = network.standardize_station(end_name)
    if end is None:
        raise QueryError(
            f"Ending station '{end_name.strip()}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    canonical_prefs: List[str] = []
    for pref in config.preferred_lines or []:
        canonical = network.standardize_line(pref)
        if canonical is None:
            raise QueryError(f"Line preference '{pref}' does not exist")
        canonical_prefs.append(canonical)
    config = dataclasses.replace(config, preferred_lines=canonical_prefs)

    src = network.get_number(start)
    dst = network.get_number(end)
    try:
        search = ShortestPath(network.graph, src, config)
        numbers, edges = search.path_with_edges(dst)
    except NoPathError as exc:
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the given constraints"
        ) from exc

    stations = [network.get_name(n) for n in numbers]
    distance_m = int(sum(edge.weight for edge in edges))
    fare = Sum_money(distance_m)
    transfers, segments = _analyze_path(stations, edges)
    transfer_count = len(transfers)
    lines: List[str] = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)
    estimated = calculate_estimated_time(distance_m, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=canonical_prefs,
        stations=stations,
        edges=edges,
        distance_m=distance_m,
        fare=fare,
        transfer_count=transfer_count,
        transfers=transfers,
        segments=segments,
        lines=lines,
        estimated_minutes=estimated,
    )


def _analyze_path(stations: List[str], edges: List[Edge]):
    """Split a path into line segments and identify transfer stations."""
    transfers: List[TransferInfo] = []
    segments: List[LineSegment] = []
    if not edges:
        return transfers, segments

    current_line = edges[0].line
    seg_start_name = stations[0]
    seg_start_idx = 0
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            # stations[i] is the interchange between edges[i-1] and edges[i].
            segments.append(
                LineSegment(current_line, seg_start_name, stations[i], i - seg_start_idx)
            )
            transfers.append(TransferInfo(stations[i], current_line, edge.line))
            current_line = edge.line
            seg_start_name = stations[i]
            seg_start_idx = i
    segments.append(
        LineSegment(
            current_line,
            seg_start_name,
            stations[-1],
            len(edges) - seg_start_idx,
        )
    )
    return transfers, segments
