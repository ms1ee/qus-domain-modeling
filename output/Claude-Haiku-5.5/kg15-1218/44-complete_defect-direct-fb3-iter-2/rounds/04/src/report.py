"""Rendering of query results: console text, JSON, summaries and file export."""

from __future__ import annotations

import json
from typing import Any, Dict

FORMAT_TEXT = "text"
FORMAT_JSON = "json"


def format_distance(meters: float) -> str:
    """Show meters for short distances and kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_summary(result: Dict[str, Any]) -> Dict[str, Any]:
    """Extract key figures from a result: distance, fare, transfers and time."""
    return {
        "total_distance_km": round(result["distance_m"] / 1000.0, 2),
        "total_fare_yuan": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def format_text(result: Dict[str, Any]) -> str:
    """Render a result as human-readable console text."""
    query = result["query"]
    path = result["path"]
    summary = build_summary(result)
    separator = "=" * 56

    lines = [
        separator,
        "Beijing Subway Fare Query",
        separator,
        f"Start: {query['start']}",
        f"End: {query['end']}",
        f"Mode: {query['mode']}",
    ]
    if query["max_transfers"] is not None:
        lines.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        lines.append(f"Line preference: {', '.join(query['line_preference'])}")

    lines.append("")
    lines.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("")
    lines.append("Line segments:")
    for segment in result["segments"]:
        stops = len(segment["stations"]) - 1
        lines.append(f"  [{segment['line']}] {segment['from']} -> {segment['to']} ({stops} stops)")

    lines.append("")
    transfers = result["transfer_stations"]
    if transfers:
        lines.append(f"Transfer stations ({len(transfers)}):")
        for transfer in transfers:
            lines.append(
                f"  * {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        lines.append("Transfer stations: none (no transfer required)")
    lines.append(f"Lines involved: {', '.join(result['lines'])}")

    lines.append("")
    lines.append(f"Total distance: {format_distance(result['distance_m'])}")
    lines.append(f"Transfers: {summary['transfer_count']}")
    lines.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    lines.append(f"Fare: {result['fare']} yuan")
    lines.append(separator)
    return "\n".join(lines)


def format_json(result: Dict[str, Any]) -> str:
    """Render a result as a JSON document for programmatic integration."""
    document = {
        "query": result["query"],
        "path": result["path"],
        "distance": {
            "meters": result["distance_m"],
            "kilometers": result["distance_km"],
        },
        "fare": result["fare"],
        "estimated_time_min": result["estimated_time_min"],
        "transfer_count": result["transfer_count"],
        "transfer_stations": result["transfer_stations"],
        "lines": result["lines"],
        "segments": result["segments"],
        "summary": build_summary(result),
    }
    return json.dumps(document, ensure_ascii=False, indent=2)


def export_result(result: Dict[str, Any], fmt: str = FORMAT_TEXT) -> str:
    """Render a result in the requested format ('text' or 'json').

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == FORMAT_TEXT:
        return format_text(result)
    if fmt == FORMAT_JSON:
        return format_json(result)
    raise ValueError(f"unsupported output format '{fmt}'")


def write_result(path: str, rendered: str) -> None:
    """Append a rendered result to a file, separated by a blank line.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(rendered)
        handle.write("\n\n")
