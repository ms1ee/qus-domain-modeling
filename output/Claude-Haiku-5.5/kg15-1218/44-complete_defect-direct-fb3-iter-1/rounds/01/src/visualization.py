"""Path visualization and export.

Provides console text rendering, structured JSON rendering, path summary
generation and file output helpers.
"""

import json
import os
from typing import Any, Dict

from route_service import RouteResult


def format_distance(distance_m: int) -> str:
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Build a structured dictionary describing the route (used for JSON output)."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
        },
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 3),
        },
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_minutes, 1),
        "lines": list(result.lines),
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "segments": [
            {"line": s.line, "start": s.start, "end": s.end, "stop_count": s.stop_count}
            for s in result.segments
        ],
    }


def format_summary(result: RouteResult) -> str:
    """Return a one-paragraph summary of key route information."""
    return (
        f"Total distance: {format_distance(result.distance_m)} | "
        f"Fare: {result.fare} yuan | "
        f"Transfers: {result.transfer_count} | "
        f"Estimated time: {result.estimated_minutes:.1f} min"
    )


def format_text(result: RouteResult) -> str:
    """Render the route as console-formatted text."""
    out = []
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {', '.join(result.line_preference)}")
    out.append("")
    out.append(f"Stations ({len(result.stations)}):")
    out.append("  " + " -> ".join(result.stations))
    out.append("")
    out.append("Line segments:")
    for idx, seg in enumerate(result.segments, 1):
        out.append(f"  {idx}. {seg.line}: {seg.start} -> {seg.end} ({seg.stop_count} stop(s))")
    out.append("")
    if result.transfers:
        out.append("Transfer stations:")
        for t in result.transfers:
            out.append(f"  Transfer at {t.station}: {t.from_line} -> {t.to_line}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_minutes:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def format_json(result: RouteResult) -> str:
    """Render the route as indented JSON text."""
    return json.dumps(build_summary(result), ensure_ascii=False, indent=2)


def write_output(content: str, path: str, append: bool = False) -> None:
    """Write content to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
