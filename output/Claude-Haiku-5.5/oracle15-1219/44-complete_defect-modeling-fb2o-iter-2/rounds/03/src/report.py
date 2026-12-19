"""Report generation: console text, JSON, and file export."""

import json
import os
from dataclasses import dataclass
from typing import Optional

from models import QueryResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)
SEPARATOR = "=" * 60


@dataclass
class Report:
    """A rendered report."""

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(distance_m: float) -> str:
    """Show meters for short distances and kilometres for long ones, with both units."""
    km = distance_m / 1000.0
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({distance_m:.0f} m)"


def format_text_report(result: QueryResult) -> str:
    """Render a human-readable console report."""
    query = result.query
    route = result.route
    summary = result.summary
    transfer_names = {point.station for point in route.transfers}

    lines = [
        SEPARATOR,
        "Beijing Subway Fare Query",
        SEPARATOR,
        f"Query time: {query.timestamp}",
        f"From: {query.start_station}",
        f"To: {query.end_station}",
        f"Mode: {query.mode}",
    ]
    if query.max_transfers is not None:
        lines.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        lines.append(f"Line preference: {query.line_preference}")
    lines.append("-" * 60)

    lines.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for index, name in enumerate(route.station_sequence, start=1):
        marker = "  [transfer]" if name in transfer_names else ""
        lines.append(f"  {index:>3}. {name}{marker}")

    lines.append("Line segments:")
    for segment in route.segments:
        lines.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({segment.stop_count} stop(s), {format_distance(segment.distance_m)})"
        )

    lines.append("Transfer stations:")
    if not route.transfers:
        lines.append("  None")
    for point in route.transfers:
        lines.append(f"  {point.station}: {point.from_line} -> {point.to_line}")

    lines.append(f"Lines involved: {', '.join(route.lines)}")
    lines.append("-" * 60)
    lines.append(f"Total distance: {format_distance(route.total_distance_m)}")
    lines.append(f"Number of transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.0f} minutes")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append(SEPARATOR)
    return "\n".join(lines)


def build_json_document(result: QueryResult) -> dict:
    """Build a JSON-serialisable dictionary describing the query result."""
    query = result.query
    route = result.route
    summary = result.summary
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
            "timestamp": query.timestamp,
        },
        "path": route.station_sequence,
        "distance_m": round(route.total_distance_m, 2),
        "distance_km": round(route.total_distance_m / 1000.0, 3),
        "fare_yuan": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": list(route.lines),
        "transfers": [
            {"station": point.station, "from_line": point.from_line, "to_line": point.to_line}
            for point in route.transfers
        ],
        "segments": [
            {
                "line": segment.line,
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "stop_count": segment.stop_count,
                "distance_m": round(segment.distance_m, 2),
            }
            for segment in route.segments
        ],
    }


def format_json_report(result: QueryResult) -> str:
    """Render the query result as a JSON document."""
    return json.dumps(build_json_document(result), ensure_ascii=False, indent=2)


def build_report(result: QueryResult, fmt: str = FORMAT_TEXT, output_file: Optional[str] = None) -> Report:
    """Render a report in the requested format.

    Raises:
        ValueError: if the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        content = format_text_report(result)
    elif fmt == FORMAT_JSON:
        content = format_json_report(result)
    else:
        raise ValueError(f"Unsupported format '{fmt}'; choose from {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, content=content, output_file=output_file)


def write_report(report: Report, output_file: Optional[str] = None) -> str:
    """Append a report to a file (one block per query).

    Returns:
        The path written to.

    Raises:
        ValueError: if no output path is available.
        OSError: if the file cannot be written.
    """
    path = output_file or report.output_file
    if not path:
        raise ValueError("no output file specified")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
    return path
