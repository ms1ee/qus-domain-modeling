"""Path query service: validation, route calculation and summary generation.

This module connects the network, the path finding algorithm and the fare
calculator. It converts shortest-path results into ``Route`` and
``PathSummary`` objects and maps failures to ``QueryError`` subclasses.
"""

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Route, RouteSegment, Transfer
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Raised when a query is invalid or cannot be answered."""


class NoRouteError(QueryError):
    """Raised when no route satisfies the query constraints."""


def validate_query(network, query):
    """Validate a query and return the official ``(start, end)`` station names.

    Raises:
        QueryError: If a station is unknown, the stations are identical, or the
            mode or transfer limit is invalid.
    """
    start = network.resolve_station_name(query.start_station)
    if start is None:
        raise QueryError(
            f"Starting station '{query.start_station}' does not exist, please check the station name"
        )
    end = network.resolve_station_name(query.end_station)
    if end is None:
        raise QueryError(
            f"Ending station '{query.end_station}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    if query.mode not in VALID_MODES:
        raise QueryError(f"Unknown query mode '{query.mode}'")
    if query.max_transfers is not None and query.max_transfers < 0:
        raise QueryError("Maximum transfers must not be negative")
    return start, end


def _build_segments(edges, names, seg_start, seg_end):
    """Create a RouteSegment covering edges[seg_start:seg_end]."""
    distance = float(sum(edges[k].distance for k in range(seg_start, seg_end)))
    return RouteSegment(
        line_name=edges[seg_start].line,
        distance_m=distance,
        station_count=seg_end - seg_start + 1,
    )


def build_route(network, nodes, edges):
    """Convert a station-number path into a Route with segments and transfers.

    Args:
        network: The SubwayNetwork used for name lookup.
        nodes: Station numbers from source to destination.
        edges: Edges between consecutive stations.
    """
    names = [network.name_of(number) for number in nodes]
    total = float(sum(edge.distance for edge in edges))
    segments = []
    transfers = []
    lines = []
    if edges:
        seg_start = 0
        for i, edge in enumerate(edges):
            if edge.line not in lines:
                lines.append(edge.line)
            if i > 0 and edges[i - 1].line != edge.line:
                segments.append(_build_segments(edges, names, seg_start, i))
                transfers.append(
                    Transfer(station_name=names[i], from_line=edges[i - 1].line, to_line=edge.line)
                )
                seg_start = i
        segments.append(_build_segments(edges, names, seg_start, len(edges)))
    return Route(
        station_sequence=names,
        total_distance_m=total,
        transfer_count=len(transfers),
        involved_lines=lines,
        segments=segments,
        transfers=transfers,
    )


def build_summary(route):
    """Extract the key figures (distance, fare, transfers, time) from a route.

    Raises:
        QueryError: If the fare or time calculation fails.
    """
    try:
        fare = Sum_money(route.total_distance_m)
        minutes = calculate_estimated_time(route.total_distance_m, route.transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc
    return PathSummary(
        total_distance_km=round(route.total_distance_m / 1000.0, 3),
        total_fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=minutes,
    )


def run_query(network, query):
    """Answer a path query.

    Returns:
        tuple: ``(route, summary)``.

    Raises:
        QueryError: For invalid input, path calculation failures or fare failures.
        NoRouteError: If no route satisfies the constraints.
    """
    start, end = validate_query(network, query)
    preferred = [query.line_preference] if query.line_preference else []
    try:
        config = PathfindingConfig(query.mode, query.max_transfers, preferred)
        search = ShortestPath(network.graph, network.number_of(start), config)
        nodes, edges = search.path_with_edges(network.number_of(end))
    except (ValueError, KeyError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    if not nodes:
        constraint = ""
        if query.max_transfers is not None:
            constraint = f" within {query.max_transfers} transfer(s)"
        raise NoRouteError(f"No route found from '{start}' to '{end}'{constraint}")

    route = build_route(network, nodes, edges)
    summary = build_summary(route)
    return route, summary
