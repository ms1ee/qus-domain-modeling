"""Path visualization and report export (console text and JSON)."""
from __future__ import annotations

import json
from typing import Any, Dict

from route_service import RouteResult


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short distances, kilometers for long ones.

    Examples: "850 m (0.85 km)", "12.50 km (12500 m)".
    """
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract the key summary figures of a route."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time,
        "lines": list(result.lines),
    }


def format_text_report(result: RouteResult) -> str:
    """Render a human-readable console report."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Starting station : {result.start}")
    out.append(f"Ending station   : {result.end}")
    out.append(f"Search mode      : {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers    : {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference  : {', '.join(result.preferred_lines)}")
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for idx, name in enumerate(result.stations, 1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for seg in result.segments:
        stops = len(seg.stations) - 1
        out.append(
            f"  [{seg.line}] {seg.start} -> {seg.end}, {stops} stops, "
            f"{format_distance(seg.distance_m)}"
        )
    out.append("")

    out.append("Transfer stations:")
    if not result.transfers:
        out.append("  None")
    for tp in result.transfers:
        out.append(
            f"  {tp.station}: {tp.from_line} -> {tp.to_line} "
            f"(lines at station: {', '.join(tp.station_lines)})"
        )
    out.append("")

    out.append(f"Lines involved  : {', '.join(result.lines)}")
    out.append(f"Total distance  : {format_distance(result.distance_m)}")
    out.append(f"Transfers       : {result.transfer_count}")
    out.append(f"Estimated time  : {result.estimated_time:.2f} minutes")
    out.append("")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def build_json_dict(result: RouteResult) -> Dict[str, Any]:
    """Build the structured (programmatic) representation of a route."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.stations),
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000, 2),
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_time,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "stations": list(seg.stations),
                "distance_m": seg.distance_m,
            }
            for seg in result.segments
        ],
        "transfers": [
            {
                "station": tp.station,
                "from_line": tp.from_line,
                "to_line": tp.to_line,
                "station_lines": list(tp.station_lines),
            }
            for tp in result.transfers
        ],
    }


def format_json_report(result: RouteResult) -> str:
    """Render the structured JSON report."""
    return json.dumps(build_json_dict(result), ensure_ascii=False, indent=2)


def format_report(result: RouteResult, fmt: str = "text") -> str:
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json_report(result)
    if fmt == "text":
        return format_text_report(result)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def write_report(content: str, output_file: str) -> None:
    """Write report content to a file (UTF-8), replacing any previous content."""
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
