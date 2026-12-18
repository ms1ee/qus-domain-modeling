"""Route query service: combines path search, segment analysis and fare calculation."""
try:
    import fare_calculator
    from pathfinding import ShortestPath, PathfindingConfig
    from visualization import generate_summary
except ImportError:  # imported as part of the 'src' package
    from src import fare_calculator
    from src.pathfinding import ShortestPath, PathfindingConfig
    from src.visualization import generate_summary


class RouteError(Exception):
    """Raised when a path or fare calculation cannot be completed."""


def analyze_segments(path, edges):
    """Group consecutive edges by line and detect transfer stations.

    Args:
        path: Ordered list of station names (length = len(edges) + 1).
        edges: Ordered list of Edge objects along the path.

    Returns:
        tuple: (segments, transfers) where segments is a list of dicts with keys
        line, from, to, stops, distance_m; and transfers is a list of dicts with
        keys station, from_line, to_line.
    """
    segments = []
    transfers = []
    for idx, edge in enumerate(edges):
        from_station = path[idx]
        to_station = path[idx + 1]
        if segments and segments[-1]["line"] == edge.line:
            segments[-1]["to"] = to_station
            segments[-1]["stops"] += 1
            segments[-1]["distance_m"] += edge.weight
        else:
            if segments:
                transfers.append({
                    "station": from_station,
                    "from_line": segments[-1]["line"],
                    "to_line": edge.line,
                })
            segments.append({
                "line": edge.line,
                "from": from_station,
                "to": to_station,
                "stops": 1,
                "distance_m": edge.weight,
            })
    return segments, transfers


def compute_route(network, start_name, end_name, config=None):
    """Compute the route, fare and summary between two stations.

    Args:
        network: SubwayNetwork instance.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: PathfindingConfig (defaults to shortest distance, no limits).

    Returns:
        dict: Report with keys query, found, and (when found) path, segments,
        transfers, lines, distance_m, distance_km, fare, estimated_time_min,
        transfer_count and summary. When no path exists, found is False and a
        message is provided.

    Raises:
        RouteError: If the stations are unknown or calculation fails.
    """
    config = config or PathfindingConfig()
    try:
        config.validate()
    except ValueError as exc:
        raise RouteError(str(exc)) from exc
    if not network.has_station(start_name):
        raise RouteError(f"Starting station '{start_name}' does not exist")
    if not network.has_station(end_name):
        raise RouteError(f"Ending station '{end_name}' does not exist")

    query = {
        "start": start_name,
        "end": end_name,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": list(config.preferred_lines),
    }

    src = network.station_number(start_name)
    dst = network.station_number(end_name)
    try:
        search = ShortestPath(network.graph, src, config)
    except Exception as exc:  # pragma: no cover - defensive
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(dst):
        message = "No route found between these stations"
        if config.max_transfers is not None:
            message += f" within {config.max_transfers} transfer(s)"
        return {"query": query, "found": False, "message": message}

    nodes, edges = search.path_with_edges(dst)
    path = [network.station_name(n) for n in nodes]
    transfer_count = search.get_transfer_count(dst)
    distance = sum(edge.weight for edge in edges)
    segments, transfers = analyze_segments(path, edges)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    try:
        fare = fare_calculator.Sum_money(distance)
        eta = fare_calculator.calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    report = {
        "query": query,
        "found": True,
        "path": path,
        "segments": segments,
        "transfers": transfers,
        "lines": lines,
        "distance_m": int(distance) if float(distance).is_integer() else distance,
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": eta,
        "transfer_count": transfer_count,
    }
    report["summary"] = generate_summary(report)
    return report
