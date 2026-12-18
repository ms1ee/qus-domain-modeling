"""Path summary generation and report rendering (console text and JSON)."""

import json
from dataclasses import dataclass
from typing import List, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import Path


@dataclass
class PathSummary:
    """Key figures extracted from a path."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_path(path: Path) -> PathSummary:
    """Compute distance in km, fare, transfer count and estimated time for a path."""
    return PathSummary(
        total_distance_km=path.total_distance_m / 1000.0,
        total_fare=Sum_money(path.total_distance_m),
        transfer_count=path.transfer_count,
        estimated_time_minutes=calculate_estimated_time(path.total_distance_m, path.transfer_count),
    )


def format_distance(meters: float) -> str:
    """Show short distances in meters first and long ones in kilometers first."""
    km = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def line_segments(path: Path) -> List[Tuple[str, str, str, int]]:
    """Split the route into consecutive same-line segments.

    Returns:
        list of (line name, first station, last station, number of stations).
    """
    if not path.edges:
        return []
    segments = []
    current_line = path.edges[0].line
    start_idx = 0
    for i, edge in enumerate(path.edges):
        if edge.line != current_line:
            segments.append((current_line, start_idx, i))
            current_line = edge.line
            start_idx = i
    segments.append((current_line, start_idx, len(path.stations) - 1))
    return [
        (line, path.stations[s], path.stations[e], e - s + 1)
        for line, s, e in segments
    ]


def render_text(result) -> str:
    """Render a QueryResult as human-readable console text."""
    path = result.path
    summary = result.summary
    out = [
        "=" * 56,
        "Beijing Subway Route Query",
        "=" * 56,
        f"Start: {result.start}",
        f"End: {result.end}",
        f"Mode: {result.mode}",
    ]
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference: {', '.join(result.preferred_lines)}")
    out.append("")
    out.append(f"Station sequence ({len(path.stations)} stations):")
    out.append("  " + " -> ".join(path.stations))
    out.append("")
    out.append("Line segments:")
    for line, first, last, count in line_segments(path):
        out.append(f"  [{line}] {first} -> {last} ({count} stations)")
    out.append("")
    out.append("Transfers:")
    if path.transfers:
        for transfer in path.transfers:
            out.append(f"  {transfer.station_name}: {' -> '.join(transfer.line_names)}")
    else:
        out.append("  None (no transfer required)")
    out.append(f"Transfer count: {path.transfer_count}")
    out.append(f"Involved lines: {', '.join(path.involved_lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(path.total_distance_m)}")
    out.append(f"Estimated time: about {summary.estimated_time_minutes:.0f} minutes")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 56)
    return "\n".join(out)


def render_json(result) -> str:
    """Render a QueryResult as a JSON document for programmatic use."""
    path = result.path
    summary = result.summary
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines[0] if result.preferred_lines else None,
        },
        "path": path.stations,
        "distance_m": round(path.total_distance_m, 2),
        "distance_km": round(summary.total_distance_km, 3),
        "fare": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": path.transfer_count,
        "transfers": [
            {"station": t.station_name, "lines": t.line_names} for t in path.transfers
        ],
        "involved_lines": path.involved_lines,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
