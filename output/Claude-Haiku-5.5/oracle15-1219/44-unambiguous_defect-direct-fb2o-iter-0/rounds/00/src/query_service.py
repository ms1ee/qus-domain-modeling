"""Route query service: combines path search, fare and time estimation.

``query_route`` is the single entry point used by the CLI. It returns a plain
dictionary so that the reporting layer can render it as text or JSON.
"""

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import DEFAULT_MAX_TRANSFERS, MODE_COMPREHENSIVE, PathfindingConfig, ShortestPath
from subway_network import StationNotFoundError


class RouteQueryError(Exception):
    """Base error for route queries that cannot be answered."""


class NoRouteError(RouteQueryError):
    """Raised when no route satisfies the requested constraints."""


def _build_segments(names, edges):
    """Group consecutive edges on the same line into travel segments."""
    segments = []
    if not edges:
        return segments
    current = {
        "line": edges[0].line,
        "start": names[0],
        "end": names[1],
        "stations": [names[0], names[1]],
        "distance_m": edges[0].distance,
    }
    for idx in range(1, len(edges)):
        edge = edges[idx]
        next_name = names[idx + 1]
        if edge.line == current["line"]:
            current["end"] = next_name
            current["stations"].append(next_name)
            current["distance_m"] += edge.distance
        else:
            segments.append(current)
            current = {
                "line": edge.line,
                "start": names[idx],
                "end": next_name,
                "stations": [names[idx], next_name],
                "distance_m": edge.distance,
            }
    segments.append(current)
    for segment in segments:
        segment["stop_count"] = len(segment["stations"]) - 1
    return segments


def _build_transfers(segments):
    """Describe each transfer station and the lines it connects."""
    transfers = []
    for idx in range(1, len(segments)):
        transfers.append({
            "station": segments[idx]["start"],
            "from_line": segments[idx - 1]["line"],
            "to_line": segments[idx]["line"],
        })
    return transfers


def query_route(network, start_name, end_name, mode=MODE_COMPREHENSIVE,
                max_transfers=DEFAULT_MAX_TRANSFERS, preferred_lines=None):
    """Compute the route, fare and summary between two stations.

    Args:
        network: A ``SubwayNetwork`` instance.
        start_name: Starting station (any accepted spelling).
        end_name: Ending station (any accepted spelling).
        mode: Path query mode (see ``pathfinding.VALID_MODES``).
        max_transfers: Maximum number of transfers allowed (or None).
        preferred_lines: Optional list of preferred line names.

    Returns:
        dict: Query result with keys ``query``, ``path``, ``distance_m``,
        ``distance_km``, ``fare``, ``estimated_time_min``, ``transfer_count``,
        ``lines``, ``segments`` and ``transfer_stations``.

    Raises:
        RouteQueryError: For unknown stations, identical endpoints, invalid
            configuration, no route, or fare calculation failure.
    """
    try:
        start = network.resolve_station(start_name)
    except StationNotFoundError as exc:
        raise RouteQueryError(
            f"Starting station '{start_name}' does not exist, please check the station name") from exc
    try:
        end = network.resolve_station(end_name)
    except StationNotFoundError as exc:
        raise RouteQueryError(
            f"Ending station '{end_name}' does not exist, please check the station name") from exc
    if start == end:
        raise RouteQueryError("Starting station cannot be the same as the ending station")

    try:
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers,
                                   preferred_lines=preferred_lines)
        searcher = ShortestPath(network.graph, network.number_of(start), config)
    except ValueError as exc:
        raise RouteQueryError(f"Invalid query configuration: {exc}") from exc

    target = network.number_of(end)
    if not searcher.has_path_to(target):
        raise NoRouteError(
            f"No route found from '{start}' to '{end}' within {max_transfers} transfers")

    nodes, edges = searcher.path_with_edges(target)
    names = [network.name_of(node) for node in nodes]
    total_m = sum(edge.distance for edge in edges)
    segments = _build_segments(names, edges)
    transfer_stations = _build_transfers(segments)
    transfer_count = len(transfer_stations)

    try:
        fare = Sum_money(total_m)
        estimated_time = round(calculate_estimated_time(total_m, transfer_count), 1)
    except (TypeError, ValueError) as exc:
        raise RouteQueryError(f"Fare calculation failed: {exc}") from exc

    lines_involved = []
    for segment in segments:
        if segment["line"] not in lines_involved:
            lines_involved.append(segment["line"])

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines_involved,
        "segments": segments,
        "transfer_stations": transfer_stations,
    }
