"""Path visualization, summary generation and report export."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

from fare_calculator import calculate_estimated_time
from models import PathSummary, Query, Route

OUTPUT_FORMATS = ("text", "json")


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: Either "text" or "json".
        content: The rendered report content.
    """

    format: str
    content: str


def summarize_route(route: Route, fare_yuan: int) -> PathSummary:
    """Extract key figures (distance, fare, transfers, time) from a route."""
    estimated = calculate_estimated_time(route.total_distance_m, route.transfer_count)
    return PathSummary(
        total_distance_m=route.total_distance_m,
        total_fare_yuan=fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=estimated,
    )


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short trips, meters plus kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m:.0f} m ({distance_m / 1000:.2f} km)"


def _format_text(query: Query, route: Route, summary: PathSummary) -> str:
    lines: list[str] = []
    lines.append("=== Beijing Subway Fare Query ===")
    lines.append(f"From: {query.start_station}    To: {query.end_station}")
    lines.append(f"Mode: {query.mode}")
    max_t = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    lines.append(f"Max transfers: {max_t}")
    lines.append(f"Line preference: {query.line_preference or 'none'}")
    lines.append("")
    lines.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for index, station in enumerate(route.station_sequence, start=1):
        lines.append(f"  {index:>3}. {station}")
    lines.append("")
    lines.append("Line segments:")
    for line, start, end in route.segments:
        lines.append(f"  [{line}] {start} -> {end}")
    lines.append("")
    lines.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(
                f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("  None")
    lines.append("")
    lines.append(f"Involved lines: {', '.join(route.involved_lines)}")
    lines.append(f"Total distance: {format_distance(summary.total_distance_m)}")
    lines.append(f"Transfer count: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    return "\n".join(lines)


def _format_json(query: Query, route: Route, summary: PathSummary) -> str:
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
            "output_format": query.output_format,
        },
        "path": {
            "station_sequence": route.station_sequence,
            "station_count": len(route.station_sequence),
            "segments": [
                {"line": line, "start": start, "end": end}
                for line, start, end in route.segments
            ],
        },
        "distance": {
            "meters": round(summary.total_distance_m, 1),
            "kilometers": round(summary.total_distance_m / 1000.0, 3),
        },
        "fare": {
            "amount_yuan": summary.total_fare_yuan,
            "display": f"Fare: {summary.total_fare_yuan} yuan",
        },
        "estimated_time_minutes": round(summary.estimated_time_minutes, 1),
        "transfer_count": summary.transfer_count,
        "transfers": [
            {
                "station": transfer.station_name,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
        "involved_lines": route.involved_lines,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(query: Query, route: Route, summary: PathSummary, fmt: str = "text") -> Report:
    """Render a route and its summary as a text or JSON report.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == "text":
        return Report("text", _format_text(query, route, summary))
    if fmt == "json":
        return Report("json", _format_json(query, route, summary))
    raise ValueError(f"Unsupported output format '{fmt}'")


def write_report(path: str, content: str) -> None:
    """Append a rendered report to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
