"""Path report generation in console text and structured JSON formats."""

import json
from dataclasses import dataclass

from route_service import summarize_route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: The rendered report content.
        output_file: Target file path if exported, otherwise None.
    """
    format: str
    content: str
    output_file: str = None


def format_distance(meters):
    """Format a distance showing meters for short and kilometers for long distances."""
    kilometers = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({kilometers:.2f} km)"
    return f"{kilometers:.2f} km ({meters:.0f} m)"


def render_text(route, summary=None):
    """Render a human-readable console report."""
    if summary is None:
        summary = summarize_route(route)
    query = route.query
    lines = [
        "=" * 60,
        "Beijing Subway Fare Report",
        "=" * 60,
        f"Query: {query.start_station} -> {query.end_station}",
        f"Mode: {query.mode}",
        f"Stations ({len(route.station_names)}):",
    ]
    for index, name in enumerate(route.station_names, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("Line segments:")
    for segment in route.segments:
        lines.append(
            f"  - {segment.line}: {segment.start_station} -> {segment.end_station} "
            f"({segment.station_count} stations, {format_distance(segment.distance_meters)})"
        )

    lines.append("Transfer stations:")
    if route.transfer_stations:
        for stop in route.transfer_stations:
            lines.append(f"  - {stop.station}: {stop.from_line} -> {stop.to_line}")
    else:
        lines.append("  None")

    lines.append("Involved lines: " + ", ".join(route.involved_lines))
    lines.append(f"Total distance: {format_distance(route.total_distance_meters)}")
    lines.append(f"Transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_json(route, summary=None):
    """Render the route as a structured JSON document."""
    if summary is None:
        summary = summarize_route(route)
    query = route.query
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
        },
        "path": list(route.station_names),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "involved_lines": list(route.involved_lines),
        "transfer_stations": [
            {"station": s.station, "from_line": s.from_line, "to_line": s.to_line}
            for s in route.transfer_stations
        ],
        "segments": [
            {
                "line": seg.line,
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "station_count": seg.station_count,
                "distance_meters": round(seg.distance_meters, 2),
            }
            for seg in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(route, fmt=FORMAT_TEXT, summary=None):
    """Create a Report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"unsupported format '{fmt}'")
    if summary is None:
        summary = summarize_route(route)
    if fmt == FORMAT_JSON:
        content = render_json(route, summary)
    else:
        content = render_text(route, summary)
    return Report(format=fmt, content=content)


def export_report(report, output_file):
    """Append a report to a file, creating it if necessary.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
    report.output_file = output_file
    return output_file
