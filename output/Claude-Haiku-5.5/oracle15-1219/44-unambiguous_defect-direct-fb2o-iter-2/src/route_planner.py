"""Route planning: combines the network, Dijkstra search and fare calculation."""

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base error for route planning problems (shown to the user)."""


class PathNotFoundError(RouteError):
    """Raised when no route exists under the current constraints."""


class Route:
    """The result of a path query.

    Attributes:
        source, destination: official station names.
        config: the PathfindingConfig used.
        stations: ordered list of station names from start to end.
        edges: ordered list of Edge objects between consecutive stations.
        transfers: list of dicts describing each transfer:
            {"station", "from_line", "to_line", "lines"}.
        segments: list of dicts {"line", "stations"} describing line segments.
        distance_m: total distance in metres.
        fare: fare in yuan.
        estimated_minutes: estimated travel time in minutes.
        lines: ordered unique list of line names used.
    """

    def __init__(self, source, destination, config, stations, edges, transfers,
                 segments, distance_m, fare, estimated_minutes, lines):
        self.source = source
        self.destination = destination
        self.config = config
        self.stations = stations
        self.edges = edges
        self.transfers = transfers
        self.segments = segments
        self.distance_m = distance_m
        self.fare = fare
        self.estimated_minutes = estimated_minutes
        self.lines = lines

    @property
    def mode(self):
        return self.config.mode

    @property
    def max_transfers(self):
        return self.config.max_transfers

    @property
    def line_preference(self):
        return list(self.config.preferred_lines)

    @property
    def transfer_count(self):
        return len(self.transfers)

    @property
    def distance_km(self):
        return self.distance_m / 1000.0


def _unique(values):
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _find_transfers(network, names, edges):
    """Identify interchange stations where the travelled line changes."""
    transfers = []
    for i in range(1, len(edges)):
        prev_edge, cur_edge = edges[i - 1], edges[i]
        if prev_edge.line != cur_edge.line:
            station = names[i]
            transfers.append({
                "station": station,
                "from_line": prev_edge.line,
                "to_line": cur_edge.line,
                "lines": network.lines_of(station),
            })
    return transfers


def _build_segments(names, edges):
    """Group consecutive edges belonging to the same line into segments."""
    if not edges:
        return []
    segments = []
    start = 0
    current = edges[0].line
    for i in range(1, len(edges)):
        if edges[i].line != current:
            segments.append({"line": current, "stations": names[start:i + 1]})
            start = i
            current = edges[i].line
    segments.append({"line": current, "stations": names[start:len(edges) + 1]})
    return segments


def plan_route(network, start, end, config=None):
    """Compute the route between two official station names.

    Raises:
        RouteError: for invalid input (unknown stations, identical stations,
            or calculation failures).
        PathNotFoundError: if no route satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()

    if not network.station_exists(start):
        raise RouteError(f"Starting station '{start}' does not exist, please check the station name")
    if not network.station_exists(end):
        raise RouteError(f"Ending station '{end}' does not exist, please check the station name")
    if start == end:
        raise RouteError("Starting station cannot be the same as the ending station")

    src = network.number_of(start)
    dst = network.number_of(end)

    try:
        sp = ShortestPath(network.graph, src, config)
    except Exception as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path(dst):
        if config.max_transfers is not None:
            raise PathNotFoundError(
                f"No route from '{start}' to '{end}' found within {config.max_transfers} transfer(s)"
            )
        raise PathNotFoundError(f"No route found from '{start}' to '{end}'")

    numbers, edges = sp.path_with_edges(dst)
    names = [network.name_of(n) for n in numbers]
    distance_m = sum(edge.distance for edge in edges)
    transfers = _find_transfers(network, names, edges)
    segments = _build_segments(names, edges)
    lines = _unique([edge.line for edge in edges])

    try:
        fare = Sum_money(distance_m)
        estimated = calculate_estimated_time(distance_m, len(transfers))
    except (TypeError, ValueError) as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    return Route(
        source=start,
        destination=end,
        config=config,
        stations=names,
        edges=edges,
        transfers=transfers,
        segments=segments,
        distance_m=distance_m,
        fare=fare,
        estimated_minutes=estimated,
        lines=lines,
    )
