"""Report generation: console text, JSON structure, summaries and file export."""

import json
import os
from typing import Any, Dict

from models import RouteResult


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_path_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract the key figures of a route: distance (meters), fare, transfers and time."""
    return {
        "total_distance_meters": round(result.total_distance_m, 1),
        "total_fare_yuan": result.fare_yuan,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_time_minutes, 1),
    }


def format_text(result: RouteResult) -> str:
    """Render a route result as console-friendly text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Query: {result.start_station} -> {result.end_station}")
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    out.append(f"Mode: {result.mode}  |  Max transfers: {max_text}")
    preference = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    out.append(f"Line preference: {preference}")
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append("")

    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(result.station_sequence))
    out.append("")

    out.append("Line segments (travel order):")
    for index, segment in enumerate(result.segments, start=1):
        out.append(
            f"  {index}. {segment.line}: {segment.from_station} -> {segment.to_station} "
            f"({segment.stop_count} stops, {format_distance(segment.distance_m)})"
        )
    out.append("")

    out.append(f"Transfers ({len(result.transfers)}):")
    if not result.transfers:
        out.append("  None (direct ride)")
    for transfer in result.transfers:
        out.append(
            f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line} "
            f"(about {transfer.transfer_time_minutes:.0f} min)"
        )
    out.append("")

    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.total_distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {result.fare_yuan} yuan")
    return "\n".join(out)


def build_json_payload(result: RouteResult) -> Dict[str, Any]:
    """Build the structured (JSON-serializable) representation of a route result."""
    return {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
            "timestamp": result.timestamp.isoformat(timespec="seconds"),
        },
        "path": result.station_sequence,
        "segments": [
            {
                "line": segment.line,
                "from_station": segment.from_station,
                "to_station": segment.to_station,
                "distance_meters": round(segment.distance_m, 2),
                "stop_count": segment.stop_count,
            }
            for segment in result.segments
        ],
        "distance_meters": round(result.total_distance_m, 2),
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": round(result.estimated_time_minutes, 2),
        "transfer_count": result.transfer_count,
        "transfers": [
            {
                "station": transfer.station_name,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
                "transfer_time_minutes": transfer.transfer_time_minutes,
            }
            for transfer in result.transfers
        ],
        "lines": result.lines,
        "notes": result.notes,
        "summary": build_path_summary(result),
    }


def format_json(result: RouteResult) -> str:
    """Render a route result as an indented JSON string."""
    return json.dumps(build_json_payload(result), ensure_ascii=False, indent=2)


def render(result: RouteResult, output_format: str) -> str:
    """Render a result in the requested format ('text' or 'json')."""
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def write_report(content: str, path: str) -> str:
    """Write rendered report content to a file (UTF-8), creating folders if needed.

    Returns:
        The absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return absolute
