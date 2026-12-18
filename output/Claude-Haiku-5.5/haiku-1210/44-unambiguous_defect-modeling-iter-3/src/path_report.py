"""Path visualisation and export.

Renders a ``Path`` as console text or as structured JSON, and writes reports
to files.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from models import Path, Query

SUPPORTED_FORMATS = ("text", "json")


def format_distance(meters: float) -> str:
    """Show a distance in meters together with kilometers."""
    return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"


def format_text(query: Query, path: Path) -> str:
    """Render the query result as human-readable console text."""
    rule = "=" * 64
    lines = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Query mode       : {query.mode}",
        f"Max transfers    : {query.max_transfers if query.max_transfers is not None else 'unlimited'}",
        f"Line preference  : {query.line_preference or 'none'}",
        "",
        f"Station sequence ({len(path.station_sequence)} stations):",
    ]
    for index, name in enumerate(path.station_sequence, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    for segment in path.segments:
        lines.append(
            f"  [{segment['line']}] {segment['from_station']} -> {segment['to_station']} "
            f"({segment['hops']} hops, {format_distance(float(segment['distance_meters']))})"
        )

    lines.append("")
    if path.transfer_points:
        lines.append(f"Transfer stations ({len(path.transfer_points)}):")
        for point in path.transfer_points:
            lines.append(f"  - {point['station']}: {point['from_line']} -> {point['to_line']}")
    else:
        lines.append("Transfer stations: none")

    lines.append("")
    lines.append(f"Total distance : {format_distance(path.total_distance_meters)}")
    lines.append(f"Transfers      : {path.transfer_count}")
    lines.append(f"Involved lines : {', '.join(path.involved_lines)}")
    lines.append(f"Estimated time : {path.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {path.fare} yuan")
    lines.append(rule)
    return "\n".join(lines)


def build_json_payload(query: Query, path: Path) -> Dict[str, Any]:
    """Build the structured dictionary used for JSON output."""
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": path.station_sequence,
        "distance": {
            "meters": path.total_distance_meters,
            "kilometers": path.total_distance_km,
        },
        "fare": path.fare,
        "estimated_time_minutes": path.estimated_time_minutes,
        "transfer_count": path.transfer_count,
        "involved_lines": path.involved_lines,
        "transfers": path.transfer_points,
        "segments": path.segments,
    }


def format_json(query: Query, path: Path) -> str:
    """Render the query result as indented JSON."""
    return json.dumps(build_json_payload(query, path), ensure_ascii=False, indent=2)


def render(query: Query, path: Path, output_format: str = "text") -> str:
    """Render a path report in the requested format (``text`` or ``json``)."""
    if output_format == "text":
        return format_text(query, path)
    if output_format == "json":
        return format_json(query, path)
    raise ValueError(f"unsupported output format {output_format!r}; expected one of {SUPPORTED_FORMATS}")


def write_report(content: str, output_file: str) -> str:
    """Write report content to a file, creating parent directories if needed.

    Returns:
        The absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    absolute = os.path.abspath(output_file)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return absolute
