"""Path visualization, summaries, and report export (text and JSON)."""

import json
import os
from dataclasses import dataclass

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: 'text' or 'json'.
        content: The rendered content.
    """

    format: str
    content: str


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km"


def distance_summary(meters):
    """Format a distance showing both meters and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(result):
    """Extract the key summary figures of a route."""
    return {
        "total_distance_km": round(result.total_distance_m / 1000.0, 3),
        "total_fare_yuan": result.fare_yuan,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time_min,
    }


def render_text(result):
    """Render a console-friendly text report."""
    summary = build_summary(result)
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    preference = ", ".join(result.preferred_lines) if result.preferred_lines else "none"

    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route Report")
    out.append("=" * 60)
    out.append(f"From: {result.start}")
    out.append(f"To: {result.end}")
    out.append(f"Mode: {result.mode}")
    out.append(f"Max transfers: {max_t}")
    out.append(f"Line preference: {preference}")
    out.append("")
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for idx, name in enumerate(result.stations, start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        out.append(
            f"  [{seg['line']}] {seg['start']} -> {seg['end']} "
            f"({seg['hops']} hops, {format_distance(seg['distance_m'])})"
        )
    out.append("")
    out.append(f"Transfers ({len(result.transfers)}):")
    if not result.transfers:
        out.append("  None")
    for t in result.transfers:
        out.append(f"  {t['station']}: {t['from_line']} -> {t['to_line']}")
    out.append("")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Total distance: {distance_summary(result.total_distance_m)}")
    out.append(f"Transfer count: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_minutes']:.1f} minutes")
    out.append(f"Fare: {summary['total_fare_yuan']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_payload(result):
    """Build the structured (JSON-serializable) representation of a route."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": result.stations,
        "distance": {
            "meters": round(result.total_distance_m, 1),
            "kilometers": summary["total_distance_km"],
        },
        "fare_yuan": summary["total_fare_yuan"],
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": summary["transfer_count"],
        "lines": result.lines,
        "transfers": result.transfers,
        "segments": result.segments,
    }


def render_json(result):
    """Render the route as an indented JSON document."""
    return json.dumps(build_json_payload(result), ensure_ascii=False, indent=2)


def build_report(result, fmt=FORMAT_TEXT):
    """Build a Report in the requested format.

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == FORMAT_TEXT:
        return Report(format=fmt, content=render_text(result))
    if fmt == FORMAT_JSON:
        return Report(format=fmt, content=render_json(result))
    raise ValueError(f"Unsupported format '{fmt}'")


def write_report_file(report, path):
    """Write a report to a file, creating parent directories as needed.

    The file is overwritten with the most recent report.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
