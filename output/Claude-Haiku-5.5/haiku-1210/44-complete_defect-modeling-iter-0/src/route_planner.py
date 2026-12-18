"""Combine path search, fare calculation and summary generation into routes."""

from fare_calculator import Sum_money, calculate_estimated_time
from models import Route, Summary, Transfer
from pathfinding import ShortestPath


class NoRouteError(Exception):
    """Raised when no path satisfies the query constraints."""


def plan_route(graph, start_name, end_name, config):
    """Compute the best route between two official station names.

    Args:
        graph: The ``Graph`` of the network.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: ``PathfindingConfig`` describing the mode and constraints.

    Returns:
        Route: The computed route.

    Raises:
        KeyError: If a station name is unknown.
        NoRouteError: If the destination cannot be reached under the constraints.
        ValueError: If the configuration is invalid.
    """
    src = graph.station_to_number[start_name]
    dst = graph.station_to_number[end_name]
    search = ShortestPath(graph, src, config)
    if not search.has_path_to(dst):
        if config.max_transfers is not None:
            raise NoRouteError(
                f"No route found from '{start_name}' to '{end_name}' "
                f"within {config.max_transfers} transfers"
            )
        raise NoRouteError(f"No route found from '{start_name}' to '{end_name}'")

    numbers, edges = search.path_with_edges(dst)
    names = [graph.number_to_station[n] for n in numbers]
    total = float(sum(edge.distance for edge in edges))
    transfers = detect_transfers(names, edges)
    transfer_count = len(transfers)
    involved = _unique([edge.line for edge in edges])
    estimated = calculate_estimated_time(total, transfer_count)

    return Route(
        station_sequence=names,
        total_distance_meters=total,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated,
        involved_lines=involved,
        transfers=transfers,
        edges=edges,
    )


def detect_transfers(names, edges):
    """Identify line changes along a path.

    Args:
        names: Station names along the path.
        edges: Edges between consecutive stations.

    Returns:
        list[Transfer]: One entry per line change.
    """
    transfers = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            transfers.append(Transfer(names[i + 1], edges[i].line, edges[i + 1].line))
    return transfers


def summarize_route(route):
    """Extract key figures (distance, fare, transfers, time) from a route.

    Args:
        route: A ``Route`` instance.

    Returns:
        Summary: The summary; distance is converted to kilometres.

    Raises:
        TypeError, ValueError: If fare calculation fails.
    """
    total_fare = Sum_money(route.total_distance_meters)
    return Summary(
        total_distance_km=round(route.total_distance_meters / 1000.0, 2),
        total_fare=total_fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def _unique(items):
    """Return unique items preserving first-seen order."""
    return list(dict.fromkeys(items))
