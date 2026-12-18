"""Path visualization, summary generation and report export."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from route_planner import RouteResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_min: float


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: 'text' or 'json'.
        output_file_path: Target file path, or None if only printed.
        content: The rendered report text.
    """

    format: str
    output_file_path: Optional[str]
    content: str


def build_summary(route: RouteResult) -> PathSummary:
    """Extract the summary figures of a route."""
    return PathSummary(
        total_distance_km=round(route.total_distance_m / 1000.0, 3),
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_min=route.estimated_time_min,
    )


def format_text(route: RouteResult) -> str:
    """Render the route as console-friendly text."""
    summary = build_summary(route)
    out = []
    out.append("=" * 60)
    out.append(f"Route: {route.start_station} -> {route.end_station}")
    out.append(f"Mode: {route.mode}")
    if route.max_transfers is not None:
        out.append(f"Max transfers: {route.max_transfers}")
    if route.line_preference:
        out.append(f"Line preference: {route.line_preference}")
    out.append("-" * 60)

    out.append(f"Station sequence ({len(route.station_names)} stations):")
    for index, name in enumerate(route.station_names, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("Line segments:")
    for segment in route.segments:
        stops = len(segment.station_names) - 1
        out.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({stops} stop(s), {segment.distance_m / 1000.0:.2f} km)")

    out.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  At {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
        out.append(f"  Lines involved: {', '.join(route.lines)}")
    else:
        out.append("  None (no transfer required)")
        out.append(f"  Lines involved: {', '.join(route.lines)}")

    out.append("-" * 60)
    out.append(f"Total distance: {route.total_distance_m:.0f} m "
               f"({summary.total_distance_km:.2f} km)")
    out.append(f"Transfer count: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_min:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(route: RouteResult) -> str:
    """Render the route as a JSON document for programmatic use."""
    payload: Dict[str, Any] = {
        "query": {
            "start_station": route.start_station,
            "end_station": route.end_station,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.line_preference,
        },
        "path": route.station_names,
        "distance": {
            "meters": round(route.total_distance_m, 1),
            "kilometers": round(route.total_distance_km, 3),
        },
        "fare": route.fare,
        "estimated_time_min": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
        "lines": route.lines,
        "segments": [
            {
                "line": s.line,
                "start_station": s.start_station,
                "end_station": s.end_station,
                "stations": s.station_names,
                "distance_m": round(s.distance_m, 1),
            }
            for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def create_report(route: RouteResult, fmt: str, output_file_path: Optional[str] = None) -> Report:
    """Render a route in the requested format."""
    if fmt == FORMAT_TEXT:
        content = format_text(route)
    elif fmt == FORMAT_JSON:
        content = format_json(route)
    else:
        raise ValueError(f"unsupported format '{fmt}', expected one of {SUPPORTED_FORMATS}")
    return Report(format=fmt, output_file_path=output_file_path, content=content)


def write_report(report: Report, output_file: str, append: bool = True) -> None:
    """Write a rendered report to a file.

    Args:
        report: The report to write.
        output_file: Destination file path (parent directories are created).
        append: Append to the file if True, overwrite it otherwise.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
    report.output_file_path = output_file
