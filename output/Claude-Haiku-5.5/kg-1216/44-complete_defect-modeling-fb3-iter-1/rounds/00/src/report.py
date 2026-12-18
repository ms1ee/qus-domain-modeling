"""Path visualization, summary generation, and report export (text and JSON)."""

import json
import os
from dataclasses import dataclass

from fare_calculator import format_fare

SHORT_DISTANCE_THRESHOLD_M = 1000.0


@dataclass
class Report:
    """A rendered route report."""

    format: str
    output_file_path: object
    content: str


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers (both values)."""
    if meters < SHORT_DISTANCE_THRESHOLD_M:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def summarize(route):
    """Extract key figures: distance in km, fare, transfers, and estimated time."""
    return {
        "total_distance_km": round(route.total_distance_m / 1000.0, 2),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(route.estimated_time_min, 1),
    }


def format_text(route, query_info=None):
    """Render a console-friendly description of the route."""
    info = query_info or {}
    out = []
    out.append("Beijing Subway Route")
    out.append("=" * 50)
    out.append(f"Start: {route.start}")
    out.append(f"End: {route.end}")
    out.append(f"Mode: {route.mode}")
    if info.get("max_transfers") is not None:
        out.append(f"Max transfers: {info['max_transfers']}")
    if info.get("line_preference"):
        out.append(f"Line preference: {info['line_preference']}")
    out.append("")

    out.append(f"Station sequence ({len(route.stations)} stations):")
    for index, name in enumerate(route.stations, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(route.segments, 1):
        out.append(
            f"  {index}. {segment.line}: {segment.start} -> {segment.end} "
            f"({segment.stop_count} stops, {format_distance(segment.distance_m)})"
        )
    out.append("")

    out.append("Transfers:")
    if not route.transfers:
        out.append("  None (no transfer required)")
    else:
        for transfer in route.transfers:
            out.append(f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    out.append("")

    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(route.total_distance_m)}")
    out.append(f"Transfer count: {route.transfer_count}")
    out.append(f"Estimated time: {route.estimated_time_min:.0f} min")
    out.append(format_fare(route.fare_yuan))
    return "\n".join(out)


def to_dict(route, query_info=None):
    """Build a JSON-serialisable dictionary describing the route."""
    info = query_info or {}
    return {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.mode,
            "max_transfers": info.get("max_transfers"),
            "line_preference": info.get("line_preference"),
        },
        "path": list(route.stations),
        "distance": {
            "meters": round(route.total_distance_m, 1),
            "kilometers": round(route.total_distance_m / 1000.0, 3),
        },
        "fare_yuan": route.fare_yuan,
        "estimated_time_min": round(route.estimated_time_min, 1),
        "transfer_count": route.transfer_count,
        "lines": route.lines,
        "segments": [
            {
                "line": segment.line,
                "start": segment.start,
                "end": segment.end,
                "distance_m": round(segment.distance_m, 1),
                "stop_count": segment.stop_count,
            }
            for segment in route.segments
        ],
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
    }


def format_json(route, query_info=None):
    """Render the route as indented JSON text."""
    return json.dumps(to_dict(route, query_info), ensure_ascii=False, indent=2)


def build_report(route, fmt="text", query_info=None):
    """Create a Report in the requested format ('text' or 'json')."""
    fmt_key = str(fmt).lower()
    if fmt_key == "text":
        content = format_text(route, query_info)
    elif fmt_key == "json":
        content = format_json(route, query_info)
    else:
        raise ValueError(f"Unsupported output format: {fmt}")
    return Report(format=fmt_key, output_file_path=None, content=content)


def write_report(report, path):
    """Write the report content to a file (UTF-8). Returns the updated report."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content + "\n")
    report.output_file_path = path
    return report
