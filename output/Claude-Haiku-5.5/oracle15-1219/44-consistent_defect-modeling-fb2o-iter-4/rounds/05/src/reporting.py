"""Path visualization and export: summaries, console text and JSON reports."""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List, Tuple

from models import Route


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_route(route: Route) -> PathSummary:
    """Extract the summary figures of a route."""
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_distance(meters: float) -> str:
    """Format a distance using meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def line_segments(route: Route) -> List[Tuple[str, str, str]]:
    """Group consecutive travel on the same line.

    Returns:
        ``(line, from_station, to_station)`` tuples in travel order.
    """
    names = list(reversed(route.station_sequence))
    edges = list(reversed(route.edges))
    if not edges:
        return []

    segments: List[Tuple[str, str, str]] = []
    current_line = edges[0].line
    segment_start = names[0]
    for index, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append((current_line, segment_start, names[index]))
            current_line = edge.line
            segment_start = names[index]
    segments.append((current_line, segment_start, names[-1]))
    return segments


def build_text_report(route: Route, start: str, end: str, mode: str) -> str:
    """Build the console-formatted report."""
    summary = summarize_route(route)
    rule = "=" * 60
    lines: List[str] = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"Starting station : {start}",
        f"Ending station   : {end}",
        f"Query mode       : {mode}",
        "",
        "Station sequence (end to start):",
    ]
    for index, name in enumerate(route.station_sequence, 1):
        lines.append(f"  {index:>3}. {name}")

    lines.append("")
    lines.append("Line segments (start to end):")
    for line, begin, finish in line_segments(route):
        lines.append(f"  {line}: {begin} -> {finish}")

    lines.append("")
    lines.append(f"Total distance   : {format_distance(summary.total_distance_meters)}")
    lines.append(f"Transfers        : {summary.transfer_count}")
    if route.transfers:
        lines.append("Transfer stations:")
        for station, from_line, to_line in route.transfers:
            lines.append(f"  - {station}: {from_line} -> {to_line}")
    else:
        lines.append("Transfer stations: none")
    lines.append(f"Lines involved   : {', '.join(route.involved_lines)}")
    lines.append(f"Estimated time   : {summary.estimated_time_minutes:.1f} min")
    lines.append("")
    lines.append(f"Fare: {summary.total_fare} yuan")
    return "\n".join(lines)


def build_json_report(route: Route, start: str, end: str, mode: str) -> str:
    """Build the structured JSON report for programmatic use."""
    summary = summarize_route(route)
    payload = {
        "query": {
            "start": start,
            "end": end,
            "mode": mode,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        },
        "path": route.station_sequence,
        "distance_meters": round(summary.total_distance_meters, 2),
        "fare": summary.total_fare,
        "transfer_count": summary.transfer_count,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "involved_lines": route.involved_lines,
        "transfers": [
            {"station": station, "from_line": from_line, "to_line": to_line}
            for station, from_line, to_line in route.transfers
        ],
        "line_segments": [
            {"line": line, "from": begin, "to": finish}
            for line, begin, finish in line_segments(route)
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(route: Route, start: str, end: str, mode: str, fmt: str = "text") -> str:
    """Build a report in the requested format (``text`` or ``json``).

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == "text":
        return build_text_report(route, start, end, mode)
    if fmt == "json":
        return build_json_report(route, start, end, mode)
    raise ValueError(f"unsupported output format {fmt!r}")


def write_report(content: str, output_file: str) -> str:
    """Write report content to a UTF-8 file, creating parent directories.

    Returns:
        The absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return os.path.abspath(output_file)
