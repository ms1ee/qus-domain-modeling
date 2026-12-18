"""Query processing: input parsing, route computation and result assembly."""

from errors import InputFormatError, InvalidQueryError, NoPathError
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


def parse_query(text):
    """Parse a 'Starting Station; Ending Station' query string.

    Both the ASCII semicolon and the full-width semicolon are accepted.

    Returns:
        (str, str): starting and ending station names (unstandardized).

    Raises:
        InputFormatError: If the format is wrong or a part is empty.
    """
    if text is None or not str(text).strip():
        raise InputFormatError()
    parts = str(text).replace("；", ";").split(";")
    if len(parts) != 2:
        raise InputFormatError()
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError()
    return start, end


def build_segments(path, edges):
    """Group consecutive edges on the same line into line segments."""
    segments = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start_idx].line:
            chunk = edges[start_idx:i]
            segments.append({
                "line": edges[start_idx].line,
                "from": path[start_idx],
                "to": path[i],
                "stations": i - start_idx + 1,
                "distance_m": sum(e.weight for e in chunk),
            })
            start_idx = i
    return segments


def build_transfers(path, edges):
    """Return the transfer stations where the travel line changes."""
    transfers = []
    for k in range(1, len(edges)):
        if edges[k - 1].line != edges[k].line:
            transfers.append({
                "station": path[k],
                "from_line": edges[k - 1].line,
                "to_line": edges[k].line,
            })
    return transfers


class RouteResult:
    """Complete result of a path query.

    Attributes:
        start, end: Official starting and ending station names.
        mode, max_transfers, preferred_lines: Query configuration.
        path: List of station names from start to end.
        edges: List of Edge objects along the path.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_min: Estimated travel time in minutes.
        lines: Unique line names involved, in travel order.
        segments: Line segments (list of dicts).
        transfers: Transfer stations (list of dicts).
    """

    def __init__(self, start, end, config, path, edges, distance_m, fare,
                 transfer_count, estimated_time_min):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.preferred_lines = list(config.preferred_lines)
        self.path = list(path)
        self.edges = list(edges)
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min
        self.segments = build_segments(self.path, self.edges)
        self.transfers = build_transfers(self.path, self.edges)
        self.lines = []
        for edge in self.edges:
            if edge.line not in self.lines:
                self.lines.append(edge.line)

    @property
    def distance_km(self):
        """Total distance in kilometers, rounded to three decimals."""
        return round(self.distance_m / 1000.0, 3)

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the result."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.preferred_lines,
            },
            "path": self.path,
            "distance_m": self.distance_m,
            "distance_km": self.distance_km,
            "fare": self.fare,
            "estimated_time_min": self.estimated_time_min,
            "transfer_count": self.transfer_count,
            "lines": self.lines,
            "segments": self.segments,
            "transfers": self.transfers,
        }


def query_route(network, start, end, config=None):
    """Compute the optimal route, fare and summary between two stations.

    Args:
        network: SubwayNetwork instance.
        start: Starting station name entered by the user.
        end: Ending station name entered by the user.
        config: PathfindingConfig; defaults to shortest-distance mode.

    Returns:
        RouteResult

    Raises:
        StationNotFoundError, InvalidQueryError, NoPathError, FareCalculationError.
    """
    config = config or PathfindingConfig()
    start_num = network.resolve(start, "Starting")
    end_num = network.resolve(end, "Ending")
    if start_num == end_num:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")

    try:
        sp = ShortestPath(network.graph, start_num, config)
    except ValueError as exc:
        raise NoPathError(f"Path calculation failed: {exc}") from exc

    if not sp.has_path_to(end_num):
        raise NoPathError(
            f"No route found from '{network.station_name(start_num)}' to "
            f"'{network.station_name(end_num)}' under the current settings"
        )

    nodes, edges = sp.path_with_edges(end_num)
    path_names = [network.station_name(n) for n in nodes]
    distance_m = sum(edge.weight for edge in edges)
    transfer_count = sp.get_transfer_count(end_num)
    fare = Sum_money(distance_m)
    estimated_time = calculate_estimated_time(distance_m, transfer_count)

    return RouteResult(
        start=path_names[0],
        end=path_names[-1],
        config=config,
        path=path_names,
        edges=edges,
        distance_m=distance_m,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
    )
