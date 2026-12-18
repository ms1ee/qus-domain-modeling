"""Report generation and export for route query results.

Supports a console-oriented text format and a structured JSON format, plus
a path summary and file export.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from fare_calculator import DEFAULT_FARE_CALCULATOR

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A generated report.

    Attributes:
        format: "text" or "json".
        content: Rendered report content.
        output_file_path: File the report was exported to, or None.
    """

    format: str
    content: str
    output_file_path: str = None


def format_distance(distance_m):
    """Format a distance using meters for short and kilometers for long distances."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def summarize(route):
    """Extract the key figures of a route.

    Returns:
        dict with total distance (m and km), fare, transfer count and time.
    """
    return {
        "total_distance_m": round(route.total_distance_m, 2),
        "total_distance_km": round(route.total_distance_m / 1000.0, 2),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def format_text(result):
    """Render a query result as console text."""
    query = result.query
    route = result.route
    lines = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"From: {query.origin}",
        f"To: {query.destination}",
        f"Query mode: {route.mode}",
        f"Max transfers: {query.max_transfers if query.max_transfers is not None else 'unlimited'}",
        f"Line preference: {query.line_preference or 'none'}",
        "",
        f"Route ({len(route.station_sequence)} stations):",
        "  " + " -> ".join(route.station_sequence),
        "",
        "Line segments:",
    ]
    for index, segment in enumerate(route.segments, 1):
        lines.append(
            f"  {index}. [{segment.line_name}] {segment.start_station} -> {segment.end_station} "
            f"({segment.station_count} stations, {format_distance(segment.distance_m)})"
        )
    lines.append("")
    if route.transfers:
        lines.append(f"Transfers: {len(route.transfers)}")
        for transfer in route.transfers:
            lines.append(
                f"  - Transfer at {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("Transfers: 0 (no transfer needed)")
    lines.append(f"Involved lines: {', '.join(route.involved_lines)}")
    lines.append(f"Total distance: {format_distance(route.total_distance_m)}")
    lines.append(f"Estimated time: {route.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {route.fare_yuan} yuan")
    return "\n".join(lines)


def format_json(result):
    """Render a query result as a JSON document (string)."""
    query = result.query
    route = result.route
    payload = {
        "query": {
            "origin": query.origin,
            "destination": query.destination,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": {
            "stations": list(route.station_sequence),
            "station_count": len(route.station_sequence),
        },
        "distance": {
            "meters": round(route.total_distance_m, 2),
            "kilometers": round(route.total_distance_m / 1000.0, 2),
        },
        "fare": {
            "yuan": route.fare_yuan,
            "billed_distance_km": DEFAULT_FARE_CALCULATOR.billed_km(route.total_distance_m),
        },
        "estimated_time_minutes": route.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "transfers": [
            {
                "station": transfer.station_name,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
        "involved_lines": list(route.involved_lines),
        "segments": [
            {
                "line": segment.line_name,
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "station_count": segment.station_count,
                "distance_m": segment.distance_m,
            }
            for segment in route.segments
        ],
        "summary": summarize(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(result, fmt=FORMAT_TEXT, output_file=None):
    """Create a Report for a query result in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        content = format_text(result)
    elif fmt == FORMAT_JSON:
        content = format_json(result)
    else:
        raise ValueError(f"Unsupported format '{fmt}', expected one of: {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, content=content, output_file_path=output_file)


def export_report(report, path, append=False):
    """Write a report to a file, creating parent directories if needed.

    Args:
        report: Report to export.
        path: Destination file path.
        append: Append to an existing file instead of overwriting it.

    Returns:
        str: The path written.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    suffix = "\n\n" if append else "\n"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(report.content + suffix)
    report.output_file_path = path
    return path
