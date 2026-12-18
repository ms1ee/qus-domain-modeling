"""Path visualisation and multi-format report export.

Generates:
    * console text reports (station sequence, segments, transfers, fare)
    * structured JSON reports for programmatic use
    * path summaries (distance in km, fare, transfers, estimated time)
"""

import json
import os
from dataclasses import dataclass
from typing import Optional

from route_planner import RouteResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A generated report.

    Attributes:
        format: ``text`` or ``json``.
        content: The rendered report content.
        output_file_path: Path the report was written to, if any.
    """

    format: str
    content: str
    output_file_path: Optional[str] = None


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(result):
    """Extract the key figures of a route as a dictionary."""
    return {
        "total_distance_km": round(result.total_distance_meters / 1000.0, 2),
        "total_fare_yuan": result.fare_yuan,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time_minutes,
    }


def _transfer_description(result):
    """Return lines describing each transfer station and the lines it joins."""
    descriptions = []
    for index, station in enumerate(result.transfer_stations):
        from_line = result.segments[index].line
        to_line = result.segments[index + 1].line
        descriptions.append(f"{station} ({from_line} -> {to_line})")
    return descriptions


def render_text(result):
    """Render a human-readable console report."""
    summary = build_summary(result)
    bar = "=" * 60
    lines = [
        bar,
        "Beijing Subway Fare Query",
        bar,
        f"From: {result.start_station}",
        f"To:   {result.end_station}",
        f"Mode: {result.mode}",
    ]
    if result.max_transfers is not None:
        lines.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        lines.append(f"Preferred lines: {', '.join(result.preferred_lines)}")

    lines.append("")
    lines.append(f"Station sequence ({len(result.station_names)} stations):")
    for number, name in enumerate(result.station_names, start=1):
        lines.append(f"  {number:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    for number, segment in enumerate(result.segments, start=1):
        lines.append(
            f"  [{number}] {segment.line}: {segment.start_station} -> {segment.end_station} "
            f"({len(segment.station_names)} stations, {format_distance(segment.distance_meters)})"
        )

    lines.append("")
    lines.append("Transfer stations:")
    descriptions = _transfer_description(result)
    if descriptions:
        for description in descriptions:
            lines.append(f"  - {description}")
    else:
        lines.append("  None (direct trip)")

    lines.append("")
    lines.append(f"Lines involved: {', '.join(result.lines)}")
    lines.append(f"Total distance: {format_distance(result.total_distance_meters)}")
    lines.append(f"Transfers: {summary['transfer_count']}")
    lines.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    lines.append(f"Fare: {result.fare_yuan} yuan")
    lines.append(bar)
    return "\n".join(lines)


def render_json(result):
    """Render the route as a structured JSON document."""
    payload = {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.station_names),
        "distance_meters": round(result.total_distance_meters, 1),
        "distance_km": round(result.total_distance_meters / 1000.0, 2),
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": result.estimated_time_minutes,
        "transfer_count": result.transfer_count,
        "transfer_stations": list(result.transfer_stations),
        "lines": list(result.lines),
        "segments": [
            {
                "line": segment.line,
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "stations": list(segment.station_names),
                "distance_meters": round(segment.distance_meters, 1),
            }
            for segment in result.segments
        ],
        "summary": build_summary(result),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(result, fmt=FORMAT_TEXT):
    """Generate a report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return Report(format=FORMAT_TEXT, content=render_text(result))
    if fmt == FORMAT_JSON:
        return Report(format=FORMAT_JSON, content=render_json(result))
    raise ValueError(f"Unsupported format {fmt!r}; choose from {', '.join(SUPPORTED_FORMATS)}")


def write_report(report, path):
    """Write a report to a file, creating parent directories if needed.

    Returns:
        str: The path the report was written to.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
    report.output_file_path = path
    return path
