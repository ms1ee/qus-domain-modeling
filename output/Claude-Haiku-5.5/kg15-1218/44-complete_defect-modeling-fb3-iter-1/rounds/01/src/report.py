"""Path visualization and report export in text and JSON formats."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from models import Query, Route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def summarize_route(route: Route) -> Dict[str, Any]:
    """Extract the key summary figures of a route."""
    return {
        "total_distance_km": round(route.total_distance_meters / 1000.0, 2),
        "total_distance_meters": round(route.total_distance_meters, 2),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": route.estimated_time_minutes,
    }


def render_text(query: Query, route: Route) -> str:
    """Render a human-readable console report."""
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    pref_text = query.line_preference or "none"
    lines = [
        "=== Beijing Subway Route Report ===",
        f"Query           : {query.start_station} -> {query.end_station}",
        f"Mode            : {query.mode}",
        f"Max transfers   : {max_text}",
        f"Line preference : {pref_text}",
        "",
        f"Stations ({len(route.station_sequence)}): " + " -> ".join(route.station_sequence),
        "",
        "Line segments:",
    ]
    if route.segments:
        for index, segment in enumerate(route.segments, start=1):
            lines.append(
                f"  {index}. [{segment.line}] {segment.start_station} -> {segment.end_station} "
                f"({format_distance(segment.distance_meters)})"
            )
    else:
        lines.append("  (none - start and end are the same station)")

    lines.append("")
    lines.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("  none")

    lines.extend(
        [
            "",
            f"Lines involved  : {', '.join(route.lines) if route.lines else 'none'}",
            f"Total distance  : {format_distance(route.total_distance_meters)}",
            f"Transfer count  : {route.transfer_count}",
            f"Estimated time  : {route.estimated_time_minutes:.2f} min",
            f"Fare: {route.fare_yuan} yuan",
        ]
    )
    return "\n".join(lines)


def build_json_payload(query: Query, route: Route) -> Dict[str, Any]:
    """Build the structured data representation of a route."""
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(route.total_distance_meters / 1000.0, 2),
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": route.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "segments": [
            {
                "line": seg.line,
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "distance_meters": round(seg.distance_meters, 2),
            }
            for seg in route.segments
        ],
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
        "summary": summarize_route(route),
    }


def render_json(query: Query, route: Route) -> str:
    """Render the route as a JSON document."""
    return json.dumps(build_json_payload(query, route), ensure_ascii=False, indent=2)


def render_report(query: Query, route: Route, fmt: str = FORMAT_TEXT) -> str:
    """Render a route report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return render_text(query, route)
    if fmt == FORMAT_JSON:
        return render_json(query, route)
    raise ValueError(f"Unsupported format '{fmt}', expected one of {', '.join(SUPPORTED_FORMATS)}")


def write_report(content: str, path: str) -> str:
    """Write report content to a UTF-8 file, creating parent directories if needed.

    Returns:
        The absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
    return absolute
