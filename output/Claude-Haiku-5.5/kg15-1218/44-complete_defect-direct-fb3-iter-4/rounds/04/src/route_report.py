"""Route planning service and report generation.

Combines the network, the shortest-path search and the fare calculation into
a RouteResult, and renders it as console text or JSON, produces summaries,
and exports reports to files.
"""

import json
import os

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Base class for errors raised while answering a route query."""


class NoRouteError(RouteError):
    """Raised when no route satisfies the query constraints."""


class FareCalculationError(RouteError):
    """Raised when the fare cannot be calculated for a route."""


class RouteResult:
    """Result of a route query.

    Attributes:
        start, end: Official station names.
        mode: Path query mode used.
        max_transfers: Transfer limit used (or None).
        line_preference: List of preferred line names used.
        stations: Ordered station names from start to end.
        segments: list of dict {"line": str, "stations": [str, ...]}.
        transfers: list of dict {"station", "from_line", "to_line", "station_lines"}.
        lines: Involved line names in order of first use.
        distance_m: Total travelled distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time: Estimated travel time in minutes.
    """

    def __init__(self, start, end, mode, max_transfers, line_preference, stations,
                 segments, transfers, lines, distance_m, fare, transfer_count,
                 estimated_time):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.line_preference = list(line_preference)
        self.stations = list(stations)
        self.segments = segments
        self.transfers = transfers
        self.lines = lines
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time = estimated_time


def plan_route(network, start_name, end_name, config=None):
    """Compute the optimal route between two stations and its fare.

    Args:
        network: A network.SubwayNetwork instance.
        start_name: Official starting station name.
        end_name: Official ending station name.
        config: Optional pathfinding.PathfindingConfig.

    Returns:
        RouteResult

    Raises:
        ValueError: If start and end are the same station.
        RouteError: If the station is unknown or path calculation fails.
        NoRouteError: If no route satisfies the constraints.
        FareCalculationError: If the fare or time cannot be calculated.
    """
    config = config or PathfindingConfig()
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")
    try:
        source = network.get_number(start_name)
        target = network.get_number(end_name)
    except KeyError as exc:
        raise RouteError(f"unknown station: {exc.args[0]}") from exc

    try:
        sp = ShortestPath(network.graph, source, config)
    except (ValueError, TypeError) as exc:
        raise RouteError(f"path calculation failed: {exc}") from exc

    if not sp.has_path_to(target):
        constraint = ""
        if config.max_transfers is not None:
            constraint = f" within {config.max_transfers} transfer(s)"
        raise NoRouteError(f"no route found from '{start_name}' to '{end_name}'{constraint}")

    nodes, edges = sp.path_with_edges(target)
    names = [network.get_name(n) for n in nodes]

    # Group consecutive edges on the same line into segments.
    segments = []
    current_line = None
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append({"line": edge.line, "stations": [names[i]]})
            current_line = edge.line
        segments[-1]["stations"].append(names[i + 1])

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    transfers = []
    for station_no, from_line, to_line in sp.transfer_stations(target):
        station = network.get_name(station_no)
        transfers.append({
            "station": station,
            "from_line": from_line,
            "to_line": to_line,
            "station_lines": network.station_lines(station),
        })

    distance = float(sp.dist_to[target])
    transfer_count = sp.get_transfer_count(target)
    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"fare calculation failed: {exc}") from exc

    return RouteResult(
        start=start_name,
        end=end_name,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=config.preferred_lines,
        stations=names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
    )


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(result):
    """Render a RouteResult as console-formatted text."""
    out = []
    out.append(f"Query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append("Line preference: " + ", ".join(result.line_preference))
    out.append("")

    out.append(f"Route ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for segment in result.segments:
        stops = len(segment["stations"]) - 1
        out.append(f"  [{segment['line']}] {segment['stations'][0]} -> "
                   f"{segment['stations'][-1]} ({stops} stops)")
    out.append("")

    if result.transfers:
        out.append(f"Transfer stations ({len(result.transfers)}):")
        for transfer in result.transfers:
            all_lines = ", ".join(transfer["station_lines"])
            out.append(f"  {transfer['station']}: {transfer['from_line']} -> "
                       f"{transfer['to_line']} (all lines: {all_lines})")
    else:
        out.append("Transfer stations: none")
    out.append("")

    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers required: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def to_dict(result):
    """Convert a RouteResult into a JSON-serializable dict."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": result.stations,
            "segments": result.segments,
        },
        "distance": {
            "meters": round(result.distance_m, 2),
            "kilometers": round(result.distance_m / 1000.0, 3),
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": result.transfers,
        "lines": result.lines,
    }


def format_json(result):
    """Render a RouteResult as a JSON document."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=2)


def summarize(result):
    """Return the key summary figures of a route."""
    return {
        "total_distance_km": round(result.distance_m / 1000.0, 3),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time,
    }


def write_report(content, output_file, append=True):
    """Write rendered report content to a file, creating parent directories if needed.

    Args:
        content: Text to write.
        output_file: Destination path.
        append: If True (default) append to the file; otherwise overwrite it.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(content)
