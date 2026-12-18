"""Path visualization and report export.

Provides console text output, structured JSON output, path summaries and
file export for route query results.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Tuple

from route_planner import RouteResult


def format_distance(meters: int) -> str:
    """Format a distance using meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_segments(result: RouteResult) -> List[Tuple[str, List[str]]]:
    """Group the route into line segments.

    Returns a list of ``(line name, station names)`` tuples. Consecutive
    segments share the transfer station at their boundary.
    """
    stations = result.stations
    edges = result.edges
    if not edges:
        return [("-", list(stations))]

    segments: List[Tuple[str, List[str]]] = []
    start_index = 0
    for index in range(1, len(edges)):
        if edges[index].line != edges[index - 1].line:
            segments.append((edges[index - 1].line, stations[start_index : index + 1]))
            start_index = index
    segments.append((edges[-1].line, stations[start_index:]))
    return segments


def build_summary(result: RouteResult) -> Dict[str, Any]:
    """Extract the key figures of a route."""
    return {
        "total_distance_km": round(result.distance_km, 3),
        "total_distance_m": result.distance_m,
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": round(result.estimated_minutes, 1),
    }


def render_text(result: RouteResult) -> str:
    """Render a route result as console-formatted text."""
    out: List[str] = []
    out.append("=" * 50)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 50)
    out.append(f"From: {result.start}")
    out.append(f"To:   {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred lines: {', '.join(result.preferred_lines)}")
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Route segments:")
    for line, segment in build_segments(result):
        out.append(f"  [{line}] " + " -> ".join(segment))
    if result.transfers:
        out.append("")
        out.append("Transfers:")
        for transfer in result.transfers:
            out.append(
                f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    out.append("")

    summary = build_summary(result)
    out.append("Summary:")
    out.append(f"  Total distance: {format_distance(result.distance_m)}")
    out.append(f"  Transfers: {summary['transfer_count']}")
    out.append(f"  Lines involved: {', '.join(result.lines)}")
    out.append(f"  Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append(f"  Fare: {result.fare} yuan")
    out.append("=" * 50)
    return "\n".join(out)


def build_report(result: RouteResult) -> Dict[str, Any]:
    """Build the structured (JSON-serializable) report of a route."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.stations),
        "distance_m": result.distance_m,
        "distance_km": summary["total_distance_km"],
        "fare_yuan": result.fare,
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": result.transfer_count,
        "transfers": list(result.transfers),
        "lines": list(result.lines),
    }


def render_json(result: RouteResult) -> str:
    """Render a route result as indented JSON."""
    return json.dumps(build_report(result), ensure_ascii=False, indent=2)


def write_output(content: str, path: str) -> None:
    """Write rendered output to a UTF-8 file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
