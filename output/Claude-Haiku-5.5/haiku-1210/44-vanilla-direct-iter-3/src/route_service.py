"""Route query service: combines path search, fare and time calculation."""
from fare_calculator import FareError, Sum_money, calculate_estimated_time
from pathfinding import ShortestPath


class RouteQueryError(Exception):
    """Raised when a route query cannot be completed."""


class RouteResult:
    """Result of a single route query.

    Attributes:
        start, end: official station names.
        mode: query mode used.
        max_transfers: transfer limit used (None = unlimited).
        line_preference: list of preferred lines used.
        stations: ordered list of station names on the path.
        segments: list of dicts {line, from, to, stations, distance_m}.
        transfers: list of dicts {station, from_line, to_line}.
        lines: ordered unique list of line names involved.
        distance_m: total distance in meters.
        fare: fare in yuan.
        transfer_count: number of transfers.
        estimated_time: estimated travel time in minutes.
    """

    def __init__(self, start, end, config, stations, segments, transfers, lines,
                 distance_m, fare, transfer_count, estimated_time):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.line_preference = list(config.preferred_lines)
        self.stations = stations
        self.segments = segments
        self.transfers = transfers
        self.lines = lines
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time = estimated_time

    def summary(self):
        """Return the key figures of the route as a dict."""
        return {
            "total_distance_km": round(self.distance_m / 1000.0, 2),
            "fare": self.fare,
            "transfers": self.transfer_count,
            "estimated_time_min": self.estimated_time,
        }

    def to_dict(self):
        """Return a JSON-serializable representation of the result."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.line_preference,
            },
            "path": self.stations,
            "distance": {
                "meters": self.distance_m,
                "kilometers": round(self.distance_m / 1000.0, 3),
            },
            "fare": self.fare,
            "estimated_time_minutes": self.estimated_time,
            "transfer_count": self.transfer_count,
            "transfer_stations": self.transfers,
            "lines": self.lines,
            "segments": self.segments,
        }


def _build_segments(names, edges):
    """Group consecutive edges on the same line into travel segments."""
    segments = []
    current = None
    for i, edge in enumerate(edges):
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": names[i],
                "to": names[i + 1],
                "stations": [names[i], names[i + 1]],
                "distance_m": 0,
            }
            segments.append(current)
        else:
            current["to"] = names[i + 1]
            current["stations"].append(names[i + 1])
        current["distance_m"] += edge.distance
    return segments


def _build_transfers(names, edges):
    """Return transfer records where the travelled line changes."""
    transfers = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return transfers


def query_route(network, start, end, config):
    """Compute the route between two official station names.

    Args:
        network: SubwayNetwork instance.
        start: official starting station name.
        end: official ending station name.
        config: PathfindingConfig.

    Returns:
        RouteResult.

    Raises:
        RouteQueryError: on invalid input, unreachable destination, or
            fare/time calculation failure.
    """
    if start == end:
        raise RouteQueryError("Starting station cannot be the same as the ending station")
    try:
        source_no = network.number_of(start)
        target_no = network.number_of(end)
    except Exception as exc:
        raise RouteQueryError(str(exc))

    try:
        search = ShortestPath(network.graph, source_no, config)
    except ValueError as exc:
        raise RouteQueryError("Path calculation failed: %s" % exc)

    if not search.has_path(target_no):
        raise RouteQueryError("No route found from '%s' to '%s' under the given constraints"
                              % (start, end))

    nodes, edges = search.path_with_edges(target_no)
    names = [network.station_name(n) for n in nodes]
    distance_m = sum(edge.distance for edge in edges)
    transfer_count = search.get_transfer_count(target_no)
    transfers = _build_transfers(names, edges)
    segments = _build_segments(names, edges)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    try:
        fare = Sum_money(distance_m)
        estimated_time = calculate_estimated_time(distance_m, transfer_count)
    except FareError as exc:
        raise RouteQueryError("Fare calculation failed: %s" % exc)

    return RouteResult(start, end, config, names, segments, transfers, lines,
                       distance_m, fare, transfer_count, estimated_time)
