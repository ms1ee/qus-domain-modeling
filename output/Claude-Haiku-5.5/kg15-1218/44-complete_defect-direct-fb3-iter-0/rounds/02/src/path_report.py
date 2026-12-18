"""Path visualization, summary generation and report export (text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


class ReportError(Exception):
    """Raised when a report cannot be generated for a path."""


def format_distance(meters) -> str:
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _build_segments(names, edges) -> list:
    """Group consecutive edges operated by the same line into segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            segment_edges = edges[start:i]
            segments.append({
                "line": edges[start].line,
                "from_station": names[start],
                "to_station": names[i],
                "stop_count": len(segment_edges),
                "distance_m": sum(e.distance for e in segment_edges),
            })
            start = i
    return segments


def _build_transfers(network, names, edges) -> list:
    """Identify transfer stations and the lines involved at each."""
    transfers = []
    for k in range(1, len(edges)):
        if edges[k - 1].line != edges[k].line:
            station = names[k]
            transfers.append({
                "station": station,
                "from_line": edges[k - 1].line,
                "to_line": edges[k].line,
                "lines_at_station": network.lines_of(station),
            })
    return transfers


def build_report(network, start_name, end_name, config, path) -> dict:
    """Build the structured report for a computed path.

    Args:
        network: The SubwayNetwork used for the query.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: The PathfindingConfig used for the query.
        path: The ShortestPath object computed from start_name.

    Returns:
        A JSON-serializable dictionary with query information, path, distance,
        fare, estimated time, transfer count, involved lines, segments and
        transfer details.

    Raises:
        ReportError: If the path cannot be produced or the fare cannot be calculated.
    """
    target = network.station_number(end_name)
    numbers, edges = path.path_with_edges(target)
    if not numbers:
        raise ReportError(f"No route found between '{start_name}' and '{end_name}'")

    names = [network.station_name(n) for n in numbers]
    total_distance = sum(edge.distance for edge in edges)
    transfer_count = path.get_transfer_count(target)

    try:
        fare = Sum_money(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise ReportError(f"Fare calculation failed: {exc}") from exc

    lines_involved = []
    for edge in edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": config.preferred_lines,
        },
        "path": names,
        "distance_m": total_distance,
        "distance_km": round(total_distance / 1000.0, 3),
        "fare": fare,
        "estimated_time_minutes": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines_involved,
        "segments": _build_segments(names, edges),
        "transfers": _build_transfers(network, names, edges),
    }


def render_text(report) -> str:
    """Render a report as console-friendly text."""
    query = report["query"]
    path = report["path"]
    out = []
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference: {', '.join(query['line_preference'])}")
    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append(f"Total distance: {format_distance(report['distance_m'])}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append(f"Estimated time: {report['estimated_time_minutes']} min")
    out.append(f"Lines involved: {', '.join(report['lines']) if report['lines'] else 'None'}")
    out.append("")
    out.append("Line segments:")
    if not report["segments"]:
        out.append("  (no travel required)")
    for segment in report["segments"]:
        out.append(f"  [{segment['line']}] {segment['from_station']} -> {segment['to_station']} "
                   f"({segment['stop_count']} stop(s), {format_distance(segment['distance_m'])})")
    out.append("")
    out.append("Transfer stations:")
    if not report["transfers"]:
        out.append("  (none)")
    for transfer in report["transfers"]:
        out.append(f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
                   f"(lines at station: {', '.join(transfer['lines_at_station'])})")
    out.append("")
    out.append(f"Fare: {report['fare']} yuan")
    return "\n".join(out)


def render_json(report) -> str:
    """Render a report as indented JSON for programmatic integration."""
    return json.dumps(report, ensure_ascii=False, indent=2)


def render(report, fmt="text") -> str:
    """Render a report in the requested format ("text" or "json")."""
    if fmt == "json":
        return render_json(report)
    if fmt == "text":
        return render_text(report)
    raise ValueError(f"Unsupported format: {fmt}")
