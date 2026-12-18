"""Rendering of query results as console text or JSON, and file export."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from query_service import QueryResult


@dataclass
class PathSummary:
    """Key figures extracted from a query result."""

    distance_meters: float
    distance_km: float
    fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_path(result: QueryResult) -> PathSummary:
    """Extract the summary figures (distance, fare, transfers, time)."""
    return PathSummary(
        distance_meters=round(result.distance_meters, 1),
        distance_km=result.distance_km,
        fare=result.fare,
        transfer_count=result.transfer_count,
        estimated_time_minutes=result.estimated_time_minutes,
    )


def render_text(result: QueryResult) -> str:
    """Render a human-readable console report of a route."""
    summary = summarize_path(result)
    rule = "-" * 60
    out = [
        "=" * 60,
        f"Route: {result.start} -> {result.end}",
        f"Mode: {result.mode}",
    ]
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Preferred lines: {', '.join(result.line_preference)}")
    out.append(rule)
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append(rule)
    out.append("Line segments:")
    for seg in result.segments:
        out.append(f"  {seg.line}: {seg.start} -> {seg.end} ({seg.stops} stops)")
    out.append("Transfers:")
    if not result.transfers:
        out.append("  None (no transfer required)")
    for tr in result.transfers:
        out.append(f"  {tr.station}: {tr.from_line} -> {tr.to_line} "
                   f"(station lines: {', '.join(tr.station_lines)})")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(rule)
    out.append(f"Total distance: {summary.distance_meters:.0f} m "
               f"({summary.distance_km:.2f} km)")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_dict(result: QueryResult) -> dict:
    """Convert a query result into a JSON-serializable dictionary."""
    summary = summarize_path(result)
    return {
        "query": {
            "start_station": result.start,
            "end_station": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": result.stations,
            "station_count": len(result.stations),
            "segments": [
                {"line": seg.line, "start": seg.start,
                 "end": seg.end, "stops": seg.stops}
                for seg in result.segments
            ],
        },
        "distance_meters": summary.distance_meters,
        "distance_km": summary.distance_km,
        "fare": summary.fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": [
            {"station": tr.station, "from_line": tr.from_line,
             "to_line": tr.to_line, "station_lines": tr.station_lines}
            for tr in result.transfers
        ],
        "lines": result.lines,
    }


def render_json(results: list[QueryResult]) -> str:
    """Render a list of query results as a JSON array string."""
    return json.dumps([to_dict(r) for r in results], ensure_ascii=False, indent=2)


def render_session_text(results: list[QueryResult]) -> str:
    """Render several text reports separated by blank lines."""
    return "\n\n".join(render_text(r) for r in results)


def write_report(content: str, output_file: str) -> str:
    """Write report content to a UTF-8 file, creating parent directories.

    Returns the absolute path of the written file.

    Raises:
        OSError: if the file cannot be written.
    """
    path = os.path.abspath(output_file)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return path
