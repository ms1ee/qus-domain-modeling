"""Rendering of route results as console text, JSON, and output files."""

import json
from dataclasses import dataclass


@dataclass
class Report:
    """A rendered route report.

    Attributes:
        format: 'text' or 'json'.
        content: the rendered content.
        output_file: destination path, or None.
    """

    format: str
    content: str
    output_file: object = None


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones, both shown."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(route):
    """Render a route as human-readable console text."""
    query = route.query
    output = []
    output.append("=" * 56)
    output.append("Beijing Subway Fare Query Result")
    output.append("=" * 56)
    output.append(f"Starting station : {route.start_station}")
    output.append(f"Ending station   : {route.end_station}")
    output.append(f"Query mode       : {query.mode}")
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    output.append(f"Max transfers    : {max_text}")
    output.append(f"Line preference  : {query.line_preference or 'none'}")
    output.append("")

    output.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, 1):
        output.append(f"  {index:>3}. {name}")
    output.append("")

    output.append("Line segments:")
    for segment in route.segments:
        output.append(
            f"  [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]} "
            f"({len(segment.stations)} stations)"
        )
    output.append("")

    output.append(f"Transfers: {route.transfer_count}")
    if route.transfers:
        for transfer in route.transfers:
            output.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        output.append("  (no transfer required)")
    output.append(f"Lines involved: {', '.join(route.lines)}")
    output.append("")

    output.append(f"Total distance : {format_distance(route.total_distance_meters)}")
    output.append(f"Estimated time : {route.estimated_time_minutes:.1f} minutes")
    output.append(f"Fare: {route.fare_yuan} yuan")
    return "\n".join(output)


def route_to_dict(route):
    """Convert a route into a JSON-serializable dictionary."""
    query = route.query
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": list(route.station_names),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(route.total_distance_km, 3),
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": round(route.estimated_time_minutes, 2),
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {"line": s.line, "stations": list(s.stations)} for s in route.segments
        ],
    }


def render_json(route, indent=2):
    """Render a route as a JSON string. Use indent=None for a single line."""
    return json.dumps(route_to_dict(route), ensure_ascii=False, indent=indent)


def build_report(route, fmt="text", output_file=None):
    """Create a Report for a route in the requested format.

    Raises:
        ValueError: if the format is unsupported.
    """
    if fmt == "text":
        content = render_text(route)
    elif fmt == "json":
        content = render_json(route, indent=None if output_file else 2)
    else:
        raise ValueError(f"Unsupported format '{fmt}'")
    return Report(format=fmt, content=content, output_file=output_file)


def write_report(report):
    """Append a report to its output file (JSON reports are written as JSON Lines).

    Raises:
        OSError: if the file cannot be written.
    """
    if not report.output_file:
        raise ValueError("Report has no output file")
    with open(report.output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
        if report.format == "text":
            handle.write("\n")
