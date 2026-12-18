"""Route planning service.

Combines the network, the path finder and the fare calculator into a single
``RouteResult`` describing a planned trip, including line segments, transfer
details, total distance, fare and estimated time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when no route can be planned between two stations."""


@dataclass
class RouteResult:
    """The outcome of a route query."""

    start: str
    end: str
    mode: str
    station_names: List[str]
    edges: List[Edge]
    segments: List[Dict] = field(default_factory=list)
    transfers: List[Dict] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    total_distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_time_min: float = 0.0
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)


def build_segments(names: List[str], edges: List[Edge]) -> List[Dict]:
    """Group consecutive edges of the same line into line segments."""
    segments: List[Dict] = []
    if not edges:
        return segments

    start_index = 0
    current_line = edges[0].line
    distance = 0

    def close_segment(end_index: int, line: str, dist: int) -> None:
        segments.append(
            {
                "line": line,
                "from_station": names[start_index],
                "to_station": names[end_index],
                "stops": end_index - start_index,
                "distance_m": dist,
                "stations": names[start_index : end_index + 1],
            }
        )

    for index, edge in enumerate(edges):
        if edge.line != current_line:
            close_segment(index, current_line, distance)
            start_index = index
            current_line = edge.line
            distance = 0
        distance += edge.weight
    close_segment(len(edges), current_line, distance)
    return segments


def build_transfers(
    network: SubwayNetwork, names: List[str], edges: List[Edge]
) -> List[Dict]:
    """Identify transfer stations along the path and the lines involved."""
    transfers: List[Dict] = []
    for index in range(len(edges) - 1):
        if edges[index].line != edges[index + 1].line:
            station = names[index + 1]
            transfers.append(
                {
                    "station": station,
                    "from_line": edges[index].line,
                    "to_line": edges[index + 1].line,
                    "lines": network.lines_of(station),
                }
            )
    return transfers


def plan_route(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: Optional[PathfindingConfig] = None,
) -> RouteResult:
    """Plan the optimal route between two (already standardised) stations.

    Raises:
        RouteError: If the stations are identical or no route satisfies the
            configuration.
    """
    config = config if config is not None else PathfindingConfig()
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    source = network.get_number(start)
    target = network.get_number(end)
    finder = ShortestPath(network.graph, source, config)

    if not finder.has_path_to(target):
        if config.max_transfers is not None:
            raise RouteError(
                f"No route from '{start}' to '{end}' within "
                f"{config.max_transfers} transfer(s)"
            )
        raise RouteError(f"No route found from '{start}' to '{end}'")

    station_ids, edges = finder.path_with_edges(target)
    names = [network.number_to_station[i] for i in station_ids]
    total_distance = sum(edge.weight for edge in edges)
    segments = build_segments(names, edges)
    transfers = build_transfers(network, names, edges)

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    transfer_count = len(transfers)
    fare = Sum_money(total_distance)
    estimated = calculate_estimated_time(total_distance, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        station_names=names,
        edges=edges,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_m=total_distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
    )
