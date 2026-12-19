"""Route planning results, summaries, and report rendering (text and JSON)."""
import json

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteNotFoundError(Exception):
    """Raised when no path exists between two stations under the constraints."""


def _build_segments(names, edges):
    """Group consecutive edges on the same line into segments."""
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({"line": edge.line, "stations": [names[index]]})
        segments[-1]["stations"].append(names[index + 1])
    return segments


class RouteSummary:
    """Summary of a planned route.

    Attributes:
        start, end: official station names.
        config: PathfindingConfig used.
        stations: station names from start to end.
        edges: Edge objects along the path.
        distance_m: total distance in meters.
        fare: fare in yuan.
        transfer_count: number of transfers.
        estimated_minutes: estimated travel time in minutes.
        segments: list of dicts {"line", "stations"}.
        transfers: list of dicts {"station", "from_line", "to_line"}.
        lines: unique line names in travel order.
    """

    def __init__(self, start, end, config, stations, edges, distance_m, fare,
                 transfer_count, estimated_minutes):
        self.start = start
        self.end = end
        self.config = config
        self.stations = list(stations)
        self.edges = list(edges)
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_minutes = estimated_minutes
        self.segments = _build_segments(self.stations, self.edges)
        self.transfers = []
        for i in range(1, len(self.segments)):
            self.transfers.append({
                "station": self.segments[i]["stations"][0],
                "from_line": self.segments[i - 1]["line"],
                "to_line": self.segments[i]["line"],
            })
        self.lines = []
        for segment in self.segments:
            if segment["line"] not in self.lines:
                self.lines.append(segment["line"])


def plan_route(network, start, end, config=None):
    """Compute the route between two official station names.

    Raises:
        ValueError: if start equals end or a name is unknown.
        RouteNotFoundError: if no path satisfies the constraints.
    """
    config = config if config is not None else PathfindingConfig()
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    if start not in network.station_to_number or end not in network.station_to_number:
        raise ValueError("Unknown station name")

    source = network.station_to_number[start]
    target = network.station_to_number[end]
    sp = ShortestPath(network.graph, source, config)
    if not sp.has_path_to(target):
        raise RouteNotFoundError(
            f"No route found from '{start}' to '{end}' with the given constraints")

    numbers, edges = sp.path_with_edges(target)
    names = [network.number_to_station[n] for n in numbers]
    distance = sum(edge.distance for edge in edges)
    fare = Sum_money(distance)
    transfers = sp.get_transfer_count(target)
    minutes = calculate_estimated_time(distance, transfers)
    return RouteSummary(start, end, config, names, edges, distance, fare, transfers, minutes)


def format_distance(meters):
    """Format a distance: meters for short, kilometers (with meters) for long."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def render_text(route):
    """Render a route as console-formatted text."""
    mode = route.config.mode
    reversed_names = list(reversed(route.stations))
    lines = []
    lines.append(f"=== Route: {route.start} -> {route.end} (mode: {mode}) ===")
    lines.append("Station sequence (end -> start): " + " -> ".join(reversed_names))
    lines.append(f"Total distance: {format_distance(route.distance_m)}")
    lines.append(f"Fare: {route.fare} yuan")
    lines.append(f"Transfers: {route.transfer_count}")
    lines.append(f"Estimated time: {route.estimated_minutes:.1f} min")
    lines.append("Lines involved: " + (", ".join(route.lines) if route.lines else "none"))
    lines.append("Segments:")
    for segment in route.segments:
        lines.append(f"  [{segment['line']}] " + " -> ".join(segment["stations"]))
    if route.transfers:
        lines.append("Transfer stations:")
        for transfer in route.transfers:
            lines.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        lines.append("Transfer stations: none")
    return "\n".join(lines)


def to_dict(route):
    """Return a JSON-serializable dict describing the route."""
    return {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.config.mode,
            "max_transfers": route.config.max_transfers,
            "line_preference": list(route.config.preferred_lines),
        },
        "path": route.stations,
        "distance_m": round(route.distance_m, 2),
        "fare": route.fare,
        "estimated_time_min": round(route.estimated_minutes, 2),
        "transfer_count": route.transfer_count,
        "lines": route.lines,
        "segments": route.segments,
        "transfers": route.transfers,
    }


def render_json(route):
    """Render a route as an indented JSON string."""
    return json.dumps(to_dict(route), ensure_ascii=False, indent=2)
