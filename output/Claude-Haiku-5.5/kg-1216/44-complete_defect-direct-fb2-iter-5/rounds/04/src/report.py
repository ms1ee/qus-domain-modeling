"""Path visualization, summary generation and report export (text and JSON)."""

import json
from typing import Any, Dict

from route_service import RouteResult


def format_distance(meters: int) -> str:
    """Format a distance: meters for short distances, kilometers (plus meters) for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract key figures of a route: distance, fare, transfers and estimated time."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_minutes, 2),
    }


def render_text(result: RouteResult) -> str:
    """Render a human readable console report."""
    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append(f"Route query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Maximum transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred lines: {', '.join(result.preferred_lines)}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(result.stations)} stations):")
    out.append("  " + " -> ".join(result.stations))

    out.append("Line segments:")
    for idx, seg in enumerate(result.segments, 1):
        out.append(f"  {idx}. [{seg.line}] {seg.start_station} -> {seg.end_station} "
                   f"({format_distance(seg.distance_m)})")

    out.append(f"Transfers: {result.transfer_count}")
    for point in result.transfers:
        out.append(f"  - Transfer at {point.station}: {point.from_line} -> {point.to_line}")
    out.append("Lines involved: " + (", ".join(result.involved_lines) or "none"))

    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(summary['total_distance_m'])}")
    out.append(f"Fare: {result.fare} yuan")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.2f} minutes")
    out.append("=" * 60)
    return "\n".join(out)


def result_to_dict(result: RouteResult) -> Dict[str, Any]:
    """Convert a route result into a JSON-serializable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.preferred_lines),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
        },
        "segments": [
            {
                "line": seg.line,
                "from": seg.start_station,
                "to": seg.end_station,
                "distance_m": seg.distance_m,
            }
            for seg in result.segments
        ],
        "transfers": [
            {
                "station": point.station,
                "from_line": point.from_line,
                "to_line": point.to_line,
            }
            for point in result.transfers
        ],
        "involved_lines": list(result.involved_lines),
        "summary": build_summary(result),
    }


def render_json(result: RouteResult) -> str:
    """Render the route result as an indented JSON document."""
    return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)


def render_result(result: RouteResult, output_format: str) -> str:
    """Render a result in the requested format ('text' or 'json')."""
    if output_format == "json":
        return render_json(result)
    return render_text(result)
