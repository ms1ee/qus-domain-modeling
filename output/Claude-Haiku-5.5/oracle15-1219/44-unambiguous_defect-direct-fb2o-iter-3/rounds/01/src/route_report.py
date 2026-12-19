"""Route query orchestration, route summaries, and report export."""

import json
import os
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered (bad station, no path, ...)."""


@dataclass
class RouteResult:
    """Result of a route query.

    Attributes:
        start, end: official station names.
        config: the PathfindingConfig used.
        stations: station names from start to end.
        edges: Edge objects along the path.
        segments: list of dicts describing each same-line segment.
        transfers: list of dicts describing each transfer station.
        lines: line names involved, in travel order without repetition.
        distance_m: total distance in meters.
        fare: fare in yuan.
        transfer_count: number of transfers.
        estimated_minutes: estimated travel time in minutes.
    """

    start: str
    end: str
    config: PathfindingConfig
    stations: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    distance_m: int = 0
    fare: int = 0
    transfer_count: int = 0
    estimated_minutes: float = 0.0


def _make_segment(names, edges, first, end):
    """Describe edges[first:end] as one same-line segment."""
    seg_edges = edges[first:end]
    return {
        "line": seg_edges[0].line,
        "start": names[first],
        "end": names[end],
        "stop_count": end - first + 1,
        "distance_m": sum(edge.distance for edge in seg_edges),
    }


def _analyze_path(names, edges):
    """Split the path into line segments and identify transfer stations."""
    segments = []
    transfers = []
    if not edges:
        return segments, transfers
    seg_start = 0
    for index in range(1, len(edges)):
        if edges[index].line != edges[index - 1].line:
            segments.append(_make_segment(names, edges, seg_start, index))
            transfers.append({
                "station": names[index],
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
            })
            seg_start = index
    segments.append(_make_segment(names, edges, seg_start, len(edges)))
    return segments, transfers


def find_route(network, start_name, end_name, config=None):
    """Compute the route, fare and summary between two stations.

    Args:
        network: a ``SubwayNetwork``.
        start_name: user-entered starting station name.
        end_name: user-entered ending station name.
        config: optional ``PathfindingConfig``.

    Returns:
        RouteResult

    Raises:
        RouteError: for unknown stations, identical stations, or unreachable targets.
    """
    config = config if config is not None else PathfindingConfig()

    start = network.resolve_station_name(start_name)
    if start is None:
        raise RouteError(f"Starting station '{start_name}' does not exist, please check the station name")
    end = network.resolve_station_name(end_name)
    if end is None:
        raise RouteError(f"Ending station '{end_name}' does not exist, please check the station name")
    if start == end:
        raise RouteError("Starting station and ending station cannot be the same")

    source_number = network.station_number(start)
    target_number = network.station_number(end)
    try:
        search = ShortestPath(network.graph, source_number, config)
    except ValueError as exc:
        raise RouteError(f"Path calculation failed: {exc}") from exc

    if not search.has_path_to(target_number):
        raise RouteError("No route found under the current settings "
                         "(try relaxing --max_transfers or --line_preference)")

    nodes, edges = search.path_with_edges(target_number)
    names = [network.station_name(number) for number in nodes]
    segments, transfers = _analyze_path(names, edges)
    distance = sum(edge.distance for edge in edges)
    transfer_count = len(transfers)

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    fare = Sum_money(distance)
    estimated = calculate_estimated_time(distance, transfer_count)

    return RouteResult(
        start=start,
        end=end,
        config=config,
        stations=names,
        edges=edges,
        segments=segments,
        transfers=transfers,
        lines=lines,
        distance_m=distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_minutes=estimated,
    )


def build_summary(result):
    """Return the key figures of a route as a dictionary."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "total_fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_minutes,
    }


def _mode_label(result):
    limit = result.config.max_transfers
    prefs = ", ".join(result.config.preferred_lines) or "none"
    return (f"Mode: {result.config.mode}  Max transfers: "
            f"{'unlimited' if limit is None else limit}  Line preference: {prefs}")


def format_text(result):
    """Render the route as console-friendly text."""
    summary = build_summary(result)
    out = []
    out.append("=" * 64)
    out.append("Beijing Subway Route Query")
    out.append(f"From: {result.start}    To: {result.end}")
    out.append(_mode_label(result))
    out.append("-" * 64)
    out.append("Route segments:")
    for segment in result.segments:
        out.append(f"  [{segment['line']}] {segment['start']} -> {segment['end']} "
                   f"({segment['stop_count']} stations, {segment['distance_m']} m)")
    out.append("Station sequence:")
    out.append("  " + " -> ".join(result.stations))
    out.append(f"Stations passed: {len(result.stations)}")
    out.append("Transfers:")
    if result.transfers:
        for transfer in result.transfers:
            out.append(f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (direct ride)")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {summary['total_distance_m']} m "
               f"({summary['total_distance_km']:.2f} km)")
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append("-" * 64)
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 64)
    return "\n".join(out)


def format_json(result):
    """Render the route as a JSON string for programmatic use."""
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.config.mode,
            "max_transfers": result.config.max_transfers,
            "line_preference": list(result.config.preferred_lines),
        },
        "path": list(result.stations),
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 2),
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_minutes,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": result.segments,
        "transfers": result.transfers,
        "summary": build_summary(result),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_report(content, path):
    """Write report text to ``path`` (UTF-8), creating parent directories if needed.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return path
