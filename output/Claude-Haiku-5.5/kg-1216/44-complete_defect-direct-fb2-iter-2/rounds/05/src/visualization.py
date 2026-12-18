"""Path visualization, summary generation and report export (text and JSON)."""
from __future__ import annotations

import json

from query_service import RouteResult


def format_distance(meters: int) -> str:
    """Format a distance showing meters and kilometers.

    Short distances are emphasised in meters, long distances in kilometers.
    """
    kilometers = meters / 1000.0
    if meters < 1000:
        return f"{meters} m ({kilometers:.2f} km)"
    return f"{kilometers:.2f} km ({meters} m)"


def build_summary(result: RouteResult) -> dict:
    """Extract the key summary figures of a route."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_minutes, 1),
    }


def render_text(result: RouteResult) -> str:
    """Render a human-readable console report for a route."""
    summary = build_summary(result)
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f"Route: {result.start} -> {result.end}")
    lines.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        lines.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        lines.append(f"Preferred lines: {', '.join(result.line_preference)}")
    lines.append("-" * 60)

    lines.append(f"Stations ({len(result.stations)}):")
    for index, station in enumerate(result.stations, start=1):
        lines.append(f"  {index:>3}. {station}")

    lines.append("-" * 60)
    lines.append("Line segments:")
    if not result.segments:
        lines.append("  (no travel required)")
    for segment in result.segments:
        stops = len(segment["stations"]) - 1
        lines.append(
            f"  [{segment['line']}] {segment['stations'][0]} -> {segment['stations'][-1]} ({stops} stops)"
        )

    lines.append("Transfers:")
    if not result.transfers:
        lines.append("  None (direct journey)")
    for transfer in result.transfers:
        lines.append(f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line}")

    lines.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'None'}")
    lines.append("-" * 60)
    lines.append(f"Total distance: {format_distance(summary['total_distance_m'])}")
    lines.append(f"Number of transfers: {summary['transfer_count']}")
    lines.append(f"Estimated time: {summary['estimated_time_min']:.0f} min")
    lines.append(f"Fare: {result.fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def to_dict(result: RouteResult) -> dict:
    """Convert a route result into a JSON-serialisable dictionary."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": result.stations,
            "segments": [
                {"line": segment["line"], "stations": segment["stations"]}
                for segment in result.segments
            ],
        },
        "distance_m": result.distance_m,
        "distance_km": summary["total_distance_km"],
        "fare": result.fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "summary": summary,
    }


def render_json(result: RouteResult) -> str:
    """Render a route report as an indented JSON document."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=2)
