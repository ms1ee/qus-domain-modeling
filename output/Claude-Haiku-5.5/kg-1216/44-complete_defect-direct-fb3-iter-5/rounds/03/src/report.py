"""Path visualization and export: console text and JSON reports."""

from __future__ import annotations

import json

from route_query import PathResult, build_segments


def format_distance(meters: float) -> str:
    """Format a distance showing meters and kilometers.

    Short distances (under 1 km) use meters as the primary unit; longer
    distances use kilometers as the primary unit. Both are always shown.
    """
    km = meters / 1000
    if meters < 1000:
        return f"{meters:g} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:g} m)"


def summarize(result: PathResult) -> dict:
    """Extract the key summary figures of a path result."""
    return {
        "total_distance_m": result.total_distance,
        "total_distance_km": round(result.total_distance / 1000, 3),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time,
    }


def format_text(result: PathResult) -> str:
    """Render a path result as human-readable console text."""
    summary = summarize(result)
    out: list[str] = []
    out.append(f"=== Route: {result.start} -> {result.end} ===")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")
    out.append("")

    out.append(f"Stations ({len(result.stations)}):")
    for idx, name in enumerate(result.stations, start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    segments = build_segments(result.stations, result.edges)
    if not segments:
        out.append("  (no travel required)")
    for line, seg_stations in segments:
        out.append(f"  [{line}] {' -> '.join(seg_stations)}")
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None")
    for t in result.transfers:
        out.append(f"  At {t['station']}: {t['from_line']} -> {t['to_line']}")
    out.append("")

    out.append(f"Total distance: {format_distance(result.total_distance)}")
    out.append(f"Transfers required: {summary['transfer_count']}")
    out.append(f"Lines involved: {', '.join(result.lines) if result.lines else 'None'}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def to_dict(result: PathResult) -> dict:
    """Convert a path result to a JSON-serialisable dictionary."""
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
                {"line": line, "stations": seg}
                for line, seg in build_segments(result.stations, result.edges)
            ],
        },
        "distance_m": result.total_distance,
        "distance_km": round(result.total_distance / 1000, 3),
        "fare": result.fare,
        "estimated_time_min": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": result.transfers,
        "lines": result.lines,
        "summary": summarize(result),
    }


def format_json(result: PathResult) -> str:
    """Render a path result as pretty-printed JSON text."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=2)
