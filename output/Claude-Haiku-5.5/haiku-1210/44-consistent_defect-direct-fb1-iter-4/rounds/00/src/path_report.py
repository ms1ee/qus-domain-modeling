"""Route report generation: path summary, console text and JSON export."""

import json

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
    NoPathError,
    ShortestPath,
)

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


def format_distance(meters):
    """Format a distance: meters for short trips, kilometres for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_summary(report):
    """Extract the key figures of a route report.

    Returns:
        dict with distance_m, fare_yuan, transfer_count and estimated_time_min.
    """
    return {
        "distance_m": report["distance"]["meters"],
        "fare_yuan": report["fare"],
        "transfer_count": report["transfer_count"],
        "estimated_time_min": report["estimated_time_minutes"],
    }


def _build_segments(network, names, edges):
    """Group consecutive edges operated by the same line into segments."""
    segments = []
    current = None
    for index, edge in enumerate(edges):
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from": names[index],
                "to": names[index + 1],
                "stations": [names[index], names[index + 1]],
                "distance_m": 0,
            }
            segments.append(current)
        else:
            current["to"] = names[index + 1]
            current["stations"].append(names[index + 1])
        current["distance_m"] += edge.distance
    return segments


def _build_transfers(network, names, edges):
    """List the transfer stations along the path."""
    transfers = []
    for index in range(1, len(edges)):
        if edges[index].line != edges[index - 1].line:
            station = names[index]
            transfers.append({
                "station": station,
                "from_line": edges[index - 1].line,
                "to_line": edges[index].line,
                "lines_at_station": network.lines_of(station),
            })
    return transfers


def build_route_report(network, start_name, end_name, config,
                       start_input=None, end_input=None):
    """Compute the optimal route and assemble a complete report dictionary.

    Args:
        network: SubwayNetwork instance.
        start_name: official starting station name.
        end_name: official ending station name.
        config: PathfindingConfig for this query.
        start_input: raw starting station text entered by the user (optional).
        end_input: raw ending station text entered by the user (optional).

    Returns:
        dict: report containing query, path, distance, fare, estimated time,
        transfer count, involved lines, segments, transfers and summary.

    Raises:
        NoPathError: if no route satisfies the constraints.
        FareCalculationError: if the fare cannot be computed.
    """
    start_num = network.number_of(start_name)
    end_num = network.number_of(end_name)
    sp = ShortestPath(network.graph, start_num, config)
    if not sp.has_path_to(end_num):
        raise NoPathError(
            f"No route found from '{start_name}' to '{end_name}' under the current settings")

    station_numbers, edges = sp.path_with_edges(end_num)
    names = [network.name_of(n) for n in station_numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = sp.get_transfer_count(end_num)
    fare = Sum_money(total_distance)
    estimated = calculate_estimated_time(total_distance, transfer_count)

    involved_lines = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    report = {
        "query": {
            "start": start_input if start_input is not None else start_name,
            "end": end_input if end_input is not None else end_name,
            "resolved_start": start_name,
            "resolved_end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance": {
            "meters": total_distance,
            "kilometers": round(total_distance / 1000.0, 2),
        },
        "fare": fare,
        "estimated_time_minutes": round(estimated, 1),
        "transfer_count": transfer_count,
        "involved_lines": involved_lines,
        "segments": _build_segments(network, names, edges),
        "transfers": _build_transfers(network, names, edges),
    }
    report["summary"] = build_summary(report)
    return report


def format_text(report):
    """Render a route report as console-friendly text."""
    q = report["query"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route and Fare Report")
    out.append("=" * 60)
    out.append(f"Starting station : {q['resolved_start']}")
    out.append(f"Ending station   : {q['resolved_end']}")
    out.append(f"Query mode       : {MODE_LABELS.get(q['mode'], q['mode'])}")
    if q["max_transfers"] is not None:
        out.append(f"Max transfers    : {q['max_transfers']}")
    if q["line_preference"]:
        out.append(f"Line preference  : {', '.join(q['line_preference'])}")
    out.append("")

    out.append("Station sequence (end -> start):")
    for index, name in enumerate(reversed(report["path"]), start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append(f"Total distance   : {format_distance(report['distance']['meters'])}")
    out.append(f"Transfers        : {report['transfer_count']}")
    out.append(f"Estimated time   : about {report['estimated_time_minutes']} min")
    out.append("")

    out.append("Line segments:")
    if report["segments"]:
        for seg in report["segments"]:
            stops = len(seg["stations"]) - 1
            out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                       f"({stops} stops, {format_distance(seg['distance_m'])})")
    else:
        out.append("  (none)")
    out.append("")

    out.append("Transfer stations:")
    if report["transfers"]:
        for tr in report["transfers"]:
            out.append(f"  {tr['station']}: {tr['from_line']} -> {tr['to_line']} "
                       f"(lines at station: {', '.join(tr['lines_at_station'])})")
    else:
        out.append("  (no transfers)")
    out.append("")

    out.append("Involved lines: " + (", ".join(report["involved_lines"]) or "(none)"))
    out.append("")
    out.append(f"Fare: {report['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(report):
    """Render a route report as a JSON string for programmatic use."""
    return json.dumps(report, ensure_ascii=False, indent=2)
