"""Report generation: console text, JSON and file export."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from service import RouteResult

SUPPORTED_FORMATS = ("text", "json")


def format_distance(meters: int) -> str:
    """Format a distance: meters for short trips, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract the key summary figures of a route."""
    return {
        "total_distance_km": round(result.total_distance_m / 1000.0, 2),
        "total_fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time_min, 1),
    }


def format_text(result: RouteResult) -> str:
    """Render a human-readable console report."""
    rule = "=" * 60
    out: List[str] = [
        rule,
        "Beijing Subway Route Report",
        rule,
        f"From: {result.start}",
        f"To: {result.end}",
        f"Mode: {result.mode}",
    ]
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference: {', '.join(result.preferred_lines)}")

    out.append("")
    out.append(f"Station sequence ({len(result.station_names)} stations):")
    for index, name in enumerate(result.station_names, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    if not result.segments:
        out.append("  None")
    for segment in result.segments:
        out.append(
            f"  [{segment['line']}] {segment['from_station']} -> "
            f"{segment['to_station']} ({segment['stops']} stops, "
            f"{format_distance(segment['distance_m'])})"
        )

    out.append("")
    out.append("Transfers:")
    if not result.transfers:
        out.append("  None")
    for transfer in result.transfers:
        out.append(
            f"  {transfer['station']}: {transfer['from_line']} -> "
            f"{transfer['to_line']} (station lines: "
            f"{', '.join(transfer['lines'])})"
        )

    out.append("")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {format_distance(result.total_distance_m)}")
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append(rule)
    return "\n".join(out)


def build_json_payload(result: RouteResult) -> Dict[str, Any]:
    """Build the structured (programmatic) representation of a route."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": result.station_names,
        "distance_m": result.total_distance_m,
        "distance_km": round(result.total_distance_m / 1000.0, 2),
        "fare": result.fare,
        "estimated_time_min": round(result.estimated_time_min, 1),
        "transfer_count": result.transfer_count,
        "transfer_stations": result.transfers,
        "lines": result.lines,
        "segments": result.segments,
        "summary": build_summary(result),
    }


def format_json(result: RouteResult) -> str:
    """Render the route as an indented JSON document."""
    return json.dumps(build_json_payload(result), ensure_ascii=False, indent=2)


def render_report(result: RouteResult, fmt: str = "text") -> str:
    """Render a route report in the requested format ('text' or 'json')."""
    if fmt == "text":
        return format_text(result)
    if fmt == "json":
        return format_json(result)
    raise ValueError(f"Unsupported output format '{fmt}'")


def append_report(path: str, content: str) -> None:
    """Append a rendered report to a file, creating parent folders if needed.

    Multiple reports appended to the same file are separated by blank lines.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
