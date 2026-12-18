"""Rendering and export of query results (console text, JSON, files)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

__all__ = ["format_text", "format_json", "export_result"]


def format_text(result: Dict[str, Any]) -> str:
    """Render a query result as human readable console text."""
    q = result["query"]
    max_t = "unlimited" if q["max_transfers"] is None else str(q["max_transfers"])
    summary = result["summary"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {q['start']}")
    out.append(f"To:   {q['end']}")
    out.append(f"Mode: {q['mode']}    Max transfers: {max_t}")
    if q["line_preference"]:
        out.append(f"Line preference: {', '.join(q['line_preference'])}")
    out.append("")
    out.append(f"Route ({len(result['path'])} stations):")
    out.append("  " + " -> ".join(result["path"]))
    out.append("")
    out.append("Line segments:")
    for seg in result["segments"]:
        stations = seg["stations"]
        out.append(f"  [{seg['line']}] {stations[0]} -> {stations[-1]} ({len(stations)} stations)")
    out.append("")
    out.append("Transfers:")
    if result["transfers"]:
        for t in result["transfers"]:
            out.append(
                f"  - {t['station']}: {t['from_line']} -> {t['to_line']} "
                f"(station lines: {', '.join(t['station_lines'])})"
            )
    else:
        out.append("  None")
    out.append("")
    out.append(f"Total distance: {result['distance_text']}")
    out.append(f"Transfers: {result['transfer_count']}")
    out.append(f"Estimated time: {result['estimated_time_min']:.1f} min")
    out.append(f"Lines involved: {', '.join(result['lines'])}")
    out.append(f"Fare: {result['fare']} yuan")
    out.append("")
    out.append(
        f"Summary: {summary['total_distance_km']:.2f} km, {summary['total_fare_yuan']} yuan, "
        f"{summary['transfer_count']} transfer(s), about {summary['estimated_time_min']:.0f} min"
    )
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result: Dict[str, Any], pretty: bool = True) -> str:
    """Render a query result as JSON (indented when ``pretty`` is True)."""
    if pretty:
        return json.dumps(result, ensure_ascii=False, indent=2)
    return json.dumps(result, ensure_ascii=False)


def export_result(
    result: Dict[str, Any],
    fmt: str,
    output_file: Optional[str] = None,
) -> Optional[str]:
    """Render ``result`` in the given format and append it to ``output_file``.

    JSON output is written as one compact object per line (JSON Lines) so that
    repeated queries produce a valid stream of records.

    Returns:
        The absolute output path, or None if no output file was given.

    Raises:
        ValueError: For unknown formats.
        OSError: If the file cannot be written.
    """
    if fmt not in ("text", "json"):
        raise ValueError(f"unsupported format {fmt!r}")
    if not output_file:
        return None
    content = format_text(result) if fmt == "text" else format_json(result, pretty=False)
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(content + "\n")
    return os.path.abspath(output_file)
