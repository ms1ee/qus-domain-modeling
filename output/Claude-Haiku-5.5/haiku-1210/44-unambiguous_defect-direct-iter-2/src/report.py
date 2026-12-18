"""Path visualization and export in console text and JSON formats."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Sequence

from models import Edge, line_key


def build_segments(station_names: Sequence[str], edges: Sequence[Edge]) -> List[Dict[str, Any]]:
    """Group consecutive stations travelled on the same line into segments.

    Returns:
        A list of dicts with keys ``line`` and ``stations``.
    """
    if not edges:
        return []
    current: Dict[str, Any] = {"line": edges[0].line, "stations": [station_names[0], station_names[1]]}
    segments = [current]
    for index in range(1, len(edges)):
        edge = edges[index]
        if line_key(edge.line) == line_key(current["line"]):
            current["stations"].append(station_names[index + 1])
        else:
            current = {"line": edge.line, "stations": [station_names[index], station_names[index + 1]]}
            segments.append(current)
    return segments


def build_summary(result: Any) -> Dict[str, Any]:
    """Build the structured (JSON-serialisable) representation of a route result."""
    segments = build_segments(result.station_names, result.edges)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": list(result.station_names),
            "station_count": len(result.station_names),
            "segments": segments,
        },
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_km, 3),
        },
        "fare": result.fare,
        "fare_tier": result.fare_tier,
        "estimated_time_minutes": round(result.estimated_time, 1),
        "transfer_count": result.transfer_count,
        "transfers": list(result.transfers),
        "lines": list(result.lines),
    }


def format_text(result: Any) -> str:
    """Render a route result as human-readable console text."""
    segments = build_segments(result.station_names, result.edges)
    out: List[str] = []
    out.append("Beijing Subway Fare Query")
    out.append("=" * 40)
    out.append("Start: %s" % result.start)
    out.append("End: %s" % result.end)
    out.append("Mode: %s" % result.mode)
    if result.max_transfers is not None:
        out.append("Max transfers: %d" % result.max_transfers)
    if result.line_preference:
        out.append("Line preference: %s" % ", ".join(result.line_preference))
    out.append("")
    out.append("Station sequence (%d stations):" % len(result.station_names))
    out.append("  " + " -> ".join(result.station_names))
    out.append("")
    out.append("Route by line:")
    for index, segment in enumerate(segments, 1):
        out.append(
            "  %d. %s (%d stations): %s"
            % (index, segment["line"], len(segment["stations"]), " -> ".join(segment["stations"]))
        )
    out.append("")
    if result.transfers:
        out.append("Transfer stations:")
        for transfer in result.transfers:
            out.append(
                "  - %s: %s -> %s" % (transfer["station"], transfer["from_line"], transfer["to_line"])
            )
    else:
        out.append("Transfer stations: none")
    out.append("Lines involved: %s" % ", ".join(result.lines))
    out.append("Transfers: %d" % result.transfer_count)
    out.append("Total distance: %d m (%.2f km)" % (result.distance_m, result.distance_km))
    out.append("Estimated time: %.1f min" % result.estimated_time)
    out.append("Fare: %d yuan" % result.fare)
    return "\n".join(out)


def format_json(result: Any) -> str:
    """Render a route result as an indented JSON document."""
    return json.dumps(build_summary(result), ensure_ascii=False, indent=2)


def render(result: Any, fmt: str) -> str:
    """Render a route result in the requested format ('text' or 'json').

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == "text":
        return format_text(result)
    if fmt == "json":
        return format_json(result)
    raise ValueError("unsupported output format '%s'" % fmt)


def write_output(content: str, path: str) -> None:
    """Write rendered content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
