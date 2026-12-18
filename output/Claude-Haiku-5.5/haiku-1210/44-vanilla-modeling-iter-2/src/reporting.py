"""Path visualization, summary generation and report export (text and JSON)."""

import json
from dataclasses import dataclass

REPORT_FORMAT_TEXT = "text"
REPORT_FORMAT_JSON = "json"
REPORT_FORMATS = (REPORT_FORMAT_TEXT, REPORT_FORMAT_JSON)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: 'text' or 'json'.
        content: Rendered content.
        output_file: Destination file path, or None if only printed.
    """

    format: str
    content: str
    output_file: str = None


def summarize_route(route):
    """Extract a PathSummary from a Route."""
    return PathSummary(
        total_distance_km=round(route.total_distance / 1000.0, 3),
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(route.estimated_time, 2),
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def line_segments(route):
    """Group the travelled edges into consecutive same-line segments.

    Returns:
        list of (line, first_station, last_station, stop_count) tuples.
    """
    names = route.station_names
    edges = route.edges
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    segment_start = 0
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append((current_line, names[segment_start], names[index],
                             index - segment_start))
            current_line = edge.line
            segment_start = index
    segments.append((current_line, names[segment_start], names[-1],
                     len(edges) - segment_start))
    return segments


def _preference_text(route):
    preferred = route.config.preferred_lines
    return ", ".join(preferred) if preferred else "none"


def render_text(route):
    """Render the route as console-formatted text."""
    summary = summarize_route(route)
    lines = []
    lines.append("=" * 60)
    lines.append("Beijing Subway Route")
    lines.append("=" * 60)
    lines.append(f"Query: {route.start} -> {route.end}")
    lines.append(f"Mode: {route.config.mode} | Max transfers: {route.config.max_transfers} "
                 f"| Line preference: {_preference_text(route)}")
    lines.append("")
    lines.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, 1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments:")
    for index, (line, first, last, stops) in enumerate(line_segments(route), 1):
        lines.append(f"  {index}. {line}: {first} -> {last} ({stops} stop(s))")
    lines.append("")
    lines.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  At {transfer.station_name}: "
                         f"{transfer.from_line} -> {transfer.to_line}")
        lines.append(f"  Lines involved: {', '.join(route.lines)}")
    else:
        lines.append("  None (no transfer required)")
        lines.append(f"  Lines involved: {', '.join(route.lines)}")
    lines.append("")
    lines.append(f"Total distance: {format_distance(route.total_distance)}")
    lines.append(f"Total distance (km): {summary.total_distance_km:.2f} km")
    lines.append(f"Number of transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min "
                 "(about 1.5 min/km + 5 min/transfer)")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_json(route):
    """Render the route as a JSON document (indented)."""
    summary = summarize_route(route)
    data = {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.config.mode,
            "max_transfers": route.config.max_transfers,
            "line_preference": route.config.preferred_lines or None,
        },
        "path": route.station_names,
        "station_count": len(route.station_names),
        "segments": [
            {"line": line, "from": first, "to": last, "stops": stops}
            for line, first, last, stops in line_segments(route)
        ],
        "total_distance_m": round(route.total_distance, 2),
        "total_distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "lines": route.lines,
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def build_report(route, fmt=REPORT_FORMAT_TEXT):
    """Build a Report in the requested format.

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == REPORT_FORMAT_TEXT:
        return Report(fmt, render_text(route))
    if fmt == REPORT_FORMAT_JSON:
        return Report(fmt, render_json(route))
    raise ValueError(f"Unsupported format '{fmt}'")


def write_report(report, path):
    """Append a report to a file (UTF-8). Each report is separated by a blank line.

    Raises:
        OSError: If the file cannot be written.
    """
    report.output_file = path
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
