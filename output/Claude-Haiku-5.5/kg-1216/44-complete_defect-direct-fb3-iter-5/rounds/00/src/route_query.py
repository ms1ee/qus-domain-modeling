"""Route query service: combines network, path search and fare calculation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class PathResult:
    """Result of a single path query.

    Attributes:
        start: Canonical starting station name.
        end: Canonical ending station name.
        mode: Path query mode used.
        max_transfers: Transfer limit used (None means unlimited).
        line_preference: Preferred lines used.
        stations: Ordered station names from start to end.
        edges: Ordered edges of the path.
        total_distance: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of line changes.
        transfers: Transfer details, each with station, from_line and to_line.
        lines: Unique subway lines involved, in order of appearance.
        estimated_time: Estimated travel time in minutes.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    line_preference: list[str]
    stations: list[str]
    edges: list[Edge]
    total_distance: float
    fare: int
    transfer_count: int
    transfers: list[dict] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    estimated_time: float = 0.0


def build_segments(stations: list[str], edges: list[Edge]) -> list[tuple[str, list[str]]]:
    """Group a path into per-line segments.

    Returns:
        A list of ``(line name, station names on that segment)`` tuples. Adjacent
        segments share the transfer station.
    """
    if not edges:
        return []
    segments: list[tuple[str, list[str]]] = []
    cur_line = edges[0].line
    seg = [stations[0], stations[1]]
    for i in range(1, len(edges)):
        if edges[i].line == cur_line:
            seg.append(stations[i + 1])
        else:
            segments.append((cur_line, seg))
            cur_line = edges[i].line
            seg = [stations[i], stations[i + 1]]
    segments.append((cur_line, seg))
    return segments


def find_transfers(stations: list[str], edges: list[Edge]) -> list[dict]:
    """Identify transfer stations on the path, with the lines joined there."""
    transfers: list[dict] = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append(
                {
                    "station": stations[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                }
            )
    return transfers


def run_query(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: Optional[PathfindingConfig] = None,
) -> PathResult:
    """Compute the optimal route, fare and summary between two stations.

    Args:
        network: The subway network.
        start: Starting station name (standardized internally).
        end: Ending station name (standardized internally).
        config: Path query configuration; defaults to shortest distance.

    Raises:
        StationNotFoundError: If a station name is unknown.
        ValueError: If start and end are the same station.
        PathNotFoundError: If no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    start_name = network.resolve_station(start)
    end_name = network.resolve_station(end)
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.station_to_number[start_name]
    target = network.station_to_number[end_name]
    sp = ShortestPath(network.graph, source, config)
    vertices, edges = sp.path_with_edges(target)
    stations = [network.number_to_station[v] for v in vertices]
    total_distance = sum(e.weight for e in edges)
    transfer_count = sp.get_transfer_count(target)

    lines: list[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    return PathResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        stations=stations,
        edges=edges,
        total_distance=total_distance,
        fare=Sum_money(total_distance),
        transfer_count=transfer_count,
        transfers=find_transfers(stations, edges),
        lines=lines,
        estimated_time=calculate_estimated_time(total_distance, transfer_count),
    )
