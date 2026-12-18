"""Route query service: combines network, path calculation and fare calculation."""

from pathfinding import PathfindingConfig, ShortestPath
from fare_calculator import Sum_money, calculate_estimated_time


class RouteQueryError(Exception):
    """Raised when a route query cannot be completed."""


def _build_segments(names, edges):
    """Group consecutive edges that share a line into line segments.

    Args:
        names: Station names along the path (len = len(edges) + 1).
        edges: Edges along the path.

    Returns:
        List of dicts with keys line, from, to, hops, distance_m.
    """
    segments = []
    if not edges:
        return segments
    start_idx = 0
    current_line = edges[0].line
    distance = edges[0].distance
    for i in range(1, len(edges)):
        if edges[i].line != current_line:
            segments.append({
                "line": current_line,
                "from": names[start_idx],
                "to": names[i],
                "hops": i - start_idx,
                "distance_m": distance,
            })
            start_idx = i
            current_line = edges[i].line
            distance = 0
        distance += edges[i].distance
    segments.append({
        "line": current_line,
        "from": names[start_idx],
        "to": names[len(edges)],
        "hops": len(edges) - start_idx,
        "distance_m": distance,
    })
    return segments


def query_route(network, start_name, end_name, config=None):
    """Compute the route, distance, fare and summary between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: Optional PathfindingConfig.

    Returns:
        dict containing query info, path, distance, fare, estimated time,
        transfer count, transfer details, lines and segments.

    Raises:
        RouteQueryError: If the path cannot be computed, does not exist under
            the given constraints, or the fare cannot be calculated.
    """
    config = config or PathfindingConfig()
    if start_name == end_name:
        raise RouteQueryError("Starting station cannot be the same as the ending station")
    try:
        src = network.number_of(start_name)
        dst = network.number_of(end_name)
        sp = ShortestPath(network.graph, src, config)
    except Exception as exc:
        raise RouteQueryError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(dst):
        raise RouteQueryError(
            f"No route found from '{start_name}' to '{end_name}' under the current constraints"
        )

    try:
        nodes, edges = sp.path_with_edges(dst)
        names = [network.name_of(n) for n in nodes]
        distance = sum(e.distance for e in edges)
        transfers = sp.get_transfer_count(dst)
        transfer_points = [
            {"station": network.name_of(s), "from_line": a, "to_line": b}
            for s, a, b in sp.get_transfer_points(dst)
        ]
        lines = []
        for e in edges:
            if e.line not in lines:
                lines.append(e.line)
        segments = _build_segments(names, edges)
    except Exception as exc:
        raise RouteQueryError(f"Path calculation failed: {exc}") from exc

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfers)
    except (TypeError, ValueError) as exc:
        raise RouteQueryError(f"Fare calculation failed: {exc}") from exc

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfers,
        "transfers": transfer_points,
        "lines": lines,
        "segments": segments,
    }
