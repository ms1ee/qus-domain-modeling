"""Route query service.

Ties together station name resolution, optimal path search, fare calculation
and travel time estimation, and produces a ``RouteResult`` that the reporting
module can render.
"""

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


class RouteResult:
    """Outcome of a single route query.

    Attributes:
        start, end: Official station names.
        mode: Query mode used.
        max_transfers: Transfer limit used (None = unlimited).
        preferred_lines: Preferred line names used.
        path: Ordered list of station names from start to end.
        edges: Ordered list of Edge objects traversed.
        segments: List of dicts describing consecutive same-line runs.
        transfers: List of dicts describing each transfer.
        lines: Ordered unique list of line names involved.
        distance_m: Total distance in meters.
        transfer_count: Number of transfers.
        fare: Fare in yuan.
        estimated_time_min: Estimated travel time in minutes.
    """

    def __init__(self, start, end, mode, max_transfers, preferred_lines, path, edges,
                 segments, transfers, lines, distance_m, transfer_count, fare,
                 estimated_time_min):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)
        self.path = path
        self.edges = edges
        self.segments = segments
        self.transfers = transfers
        self.lines = lines
        self.distance_m = distance_m
        self.transfer_count = transfer_count
        self.fare = fare
        self.estimated_time_min = estimated_time_min


def resolve_station(network, raw, role):
    """Standardize user input into an official station name.

    Args:
        network: SubwayNetwork instance.
        raw: The raw user input.
        role: "Starting" or "Ending", used in error messages.

    Raises:
        RouteError: If the input is empty or does not match any station.
    """
    text = "" if raw is None else str(raw).strip()
    if not text:
        raise RouteError(f"{role} station name is empty, please enter a station name")
    name = network.standardize_name(text)
    if name is None:
        raise RouteError(f"{role} station '{text}' does not exist, please check the station name")
    return name


def find_route(network, start, end, config=None):
    """Compute the route, fare and summary between two stations.

    Args:
        network: SubwayNetwork instance.
        start: Starting station name (raw input).
        end: Ending station name (raw input).
        config: PathfindingConfig, or None for default settings.

    Returns:
        RouteResult instance.

    Raises:
        RouteError: On invalid input, unknown stations, unreachable targets
            or calculation failures.
    """
    config = config if config is not None else PathfindingConfig()
    try:
        config.validate()
    except ValueError as exc:
        raise RouteError(f"Invalid query settings: {exc}") from exc

    start_name = resolve_station(network, start, "Starting")
    end_name = resolve_station(network, end, "Ending")
    if start_name == end_name:
        raise RouteError("Starting station cannot be the same as the ending station")

    source = network.number_of(start_name)
    target = network.number_of(end_name)
    try:
        searcher = ShortestPath(network.graph, source, config)
    except (ValueError, KeyError) as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not searcher.has_path(target):
        limit_text = "" if config.max_transfers is None else f" within {config.max_transfers} transfer(s)"
        raise RouteError(f"No route found from '{start_name}' to '{end_name}'{limit_text}")

    nodes, edges = searcher.path_with_edges(target)
    path = [network.name_of(node) for node in nodes]
    transfer_count = searcher.get_transfer_count(target)
    distance = sum(edge.distance for edge in edges)

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    segments = _build_segments(path, edges)
    transfers = _build_transfers(path, edges)
    lines = _unique_lines(edges)

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=config.preferred_lines,
        path=path,
        edges=edges,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance,
        transfer_count=transfer_count,
        fare=fare,
        estimated_time_min=estimated_time,
    )


def _build_segments(path, edges):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    if not edges:
        return segments
    segment_start = 0
    segment_distance = 0
    for index, edge in enumerate(edges):
        segment_distance += edge.distance
        is_last = index == len(edges) - 1 or edges[index + 1].line != edge.line
        if is_last:
            segments.append({
                "line": edge.line,
                "from": path[segment_start],
                "to": path[index + 1],
                "stops": index + 1 - segment_start,
                "distance_m": segment_distance,
            })
            segment_start = index + 1
            segment_distance = 0
    return segments


def _build_transfers(path, edges):
    """Describe every line change along the route."""
    transfers = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        current_line = edges[index].line
        if previous_line != current_line:
            transfers.append({
                "station": path[index],
                "from_line": previous_line,
                "to_line": current_line,
            })
    return transfers


def _unique_lines(edges):
    """Return line names in order of first use, without duplicates."""
    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    return lines
