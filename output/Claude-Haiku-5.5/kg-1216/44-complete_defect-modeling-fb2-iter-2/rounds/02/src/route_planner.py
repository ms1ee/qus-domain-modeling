"""
Route planning service combining path calculation, segment construction,
transfer detection, fare calculation and time estimation.
"""

from __future__ import annotations

from typing import Optional

from data_manager import DataManager
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Query, Route, RouteSegment, Transfer
from pathfinding import PathfindingConfig, ShortestPath


class PlanningError(Exception):
    """Base class for route planning failures."""


class PathNotFoundError(PlanningError):
    """Raised when no route exists under the given configuration."""


class PathCalculationError(PlanningError):
    """Raised when the shortest-path computation fails."""


class FareCalculationError(PlanningError):
    """Raised when the fare or time calculation fails."""


def build_segments(station_names: list[str], edges: list[Edge]) -> list[RouteSegment]:
    """Group consecutive edges on the same line into ride segments.

    ``station_names[i]`` is the start of ``edges[i]`` and ``station_names[i + 1]`` its end.
    """
    segments: list[RouteSegment] = []
    if not edges:
        return segments
    run_start = 0
    run_line = edges[0].line
    run_distance = float(edges[0].distance)
    for i in range(1, len(edges)):
        if edges[i].line == run_line:
            run_distance += edges[i].distance
        else:
            segments.append(RouteSegment(station_names[run_start], station_names[i], run_line, run_distance))
            run_start = i
            run_line = edges[i].line
            run_distance = float(edges[i].distance)
    segments.append(RouteSegment(station_names[run_start], station_names[len(edges)], run_line, run_distance))
    return segments


def build_transfers(segments: list[RouteSegment]) -> list[Transfer]:
    """Identify the transfer stations between consecutive segments."""
    transfers: list[Transfer] = []
    for before, after in zip(segments, segments[1:]):
        transfers.append(Transfer(before.to_station, before.line_name, after.line_name))
    return transfers


def plan_route(
    manager: DataManager,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Route:
    """Compute the optimal route between two official station names.

    Raises:
        PathNotFoundError: if no route satisfies the configuration.
        PathCalculationError: if the path search fails for an internal reason.
        FareCalculationError: if the fare or time calculation fails.
    """
    config = config if config is not None else PathfindingConfig()
    start_num = manager.number_for(start_name)
    end_num = manager.number_for(end_name)
    graph = manager.graph

    try:
        sp = ShortestPath(graph, start_num, config)
    except (ValueError, KeyError) as exc:
        raise PathCalculationError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(end_num):
        limit_note = ""
        if config.max_transfers is not None:
            limit_note = f" within {config.max_transfers} transfer(s)"
        raise PathNotFoundError(f"No route found from '{start_name}' to '{end_name}'{limit_note}")

    try:
        node_numbers, edges = sp.path_with_edges(end_num)
        names = [graph.station_name(n) for n in node_numbers]
        segments = build_segments(names, edges)
        transfers = build_transfers(segments)
        transfer_count = sp.get_transfer_count(end_num)
    except (KeyError, ValueError, IndexError) as exc:
        raise PathCalculationError(f"Path reconstruction failed: {exc}") from exc

    total_distance = float(sum(e.distance for e in edges))
    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"Fare calculation failed: {exc}") from exc

    involved: list[str] = []
    for segment in segments:
        if segment.line_name not in involved:
            involved.append(segment.line_name)

    query = Query(
        start_station=start_name,
        end_station=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=config.preferred_lines[0] if config.preferred_lines else None,
    )
    return Route(
        query=query,
        stations=names,
        segments=segments,
        transfers=transfers,
        total_distance_m=total_distance,
        fare_yuan=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        involved_lines=involved,
    )
