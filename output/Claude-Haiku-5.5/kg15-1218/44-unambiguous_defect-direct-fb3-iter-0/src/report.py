"""Path visualization and report export.

Generates console text, structured JSON and file output for ``RouteResult``
objects, plus a summary dictionary with the key travel figures.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

from pathfinding import RouteResult


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract key figures: distance (m and km), fare, transfers and time."""
    return {
        "total_distance_m": result.distance_m,
        "total_distance_km": round(result.distance_m / 1000.0, 2),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def format_text(result: RouteResult) -> str:
    """Render a route result as human-readable console text."""
    summary = build_summary(result)
    out = []
    out.append("=" * 60)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Maximum transfers allowed: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred lines: {', '.join(result.preferred_lines)}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for seg in result.segments:
        stops = len(seg["stations"]) - 1
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({stops} stop{'s' if stops != 1 else ''}, {seg['distance_m']} m)"
        )
    out.append("")

    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (direct trip)")
    else:
        for tr in result.transfers:
            out.append(f"  {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
    out.append(f"  Lines involved: {', '.join(result.lines)}")
    out.append("")

    out.append(
        f"Total distance: {summary['total_distance_m']} m "
        f"({summary['total_distance_km']:.2f} km)"
    )
    out.append(f"Number of transfers: {summary['transfer_count']}")
    out.append(f"Estimated travel time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_structured(result: RouteResult, query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build the structured (JSON-serialisable) representation of a route."""
    summary = build_summary(result)
    if query is None:
        query = {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        }
    return {
        "query": query,
        "path": result.stations,
        "segments": result.segments,
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": summary["transfer_count"],
        "transfers": result.transfers,
        "lines": result.lines,
    }


def format_json(result: RouteResult, query: Optional[Dict[str, Any]] = None) -> str:
    """Render a route result as an indented JSON document."""
    return json.dumps(build_structured(result, query), ensure_ascii=False, indent=2)


def write_output(content: str, path: str, append: bool = True) -> None:
    """Write report content to a file.

    Args:
        content: Text to write.
        path: Destination file path; parent directories are created if needed.
        append: Append to the file when True, otherwise overwrite it.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
