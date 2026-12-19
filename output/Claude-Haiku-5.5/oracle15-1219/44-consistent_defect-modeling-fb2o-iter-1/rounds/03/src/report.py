"""Path visualization, summary generation and report export (text and JSON)."""

import json
import os
from dataclasses import dataclass


@dataclass
class PathSummary:
    """Key information extracted from a query result."""

    total_distance_m: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report."""

    format: str
    content: str


def build_summary(result):
    """Extract a PathSummary from a QueryResult."""
    return PathSummary(
        total_distance_m=round(result.distance_m, 2),
        total_fare_yuan=result.fare_yuan,
        transfer_count=result.transfer_count,
        estimated_time_minutes=round(result.estimated_time_minutes, 2),
    )


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km"


def render_text(result):
    """Render a human-readable console report."""
    rule = "=" * 56
    thin = "-" * 56
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    pref_text = ", ".join(result.line_preference) if result.line_preference else "none"
    lines = [
        rule,
        "Beijing Subway Fare Query",
        rule,
        f"Starting station : {result.start_station}",
        f"Ending station   : {result.end_station}",
        f"Query mode       : {result.mode}",
        f"Max transfers    : {max_text}",
        f"Line preference  : {pref_text}",
        thin,
        "Station sequence (end to start):",
    ]
    for index, name in enumerate(reversed(result.stations), start=1):
        lines.append(f"  {index}. {name}")

    lines.append(thin)
    lines.append("Line segments:")
    for segment in result.segments:
        lines.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({len(segment.stations)} stations, {format_distance(segment.distance_m)})"
        )

    lines.append(thin)
    if result.transfers:
        lines.append(f"Transfers ({len(result.transfers)}):")
        for transfer in result.transfers:
            lines.append(
                f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line} "
                f"(lines: {', '.join(transfer.lines)})"
            )
    else:
        lines.append("Transfers: none")

    lines.append(thin)
    lines.append(f"Involved lines : {', '.join(result.involved_lines)}")
    lines.append(f"Total distance : {format_distance(result.distance_m)}")
    lines.append(f"Transfer count : {result.transfer_count}")
    lines.append(f"Estimated time : {result.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {result.fare_yuan} yuan")
    lines.append(rule)
    return "\n".join(lines)


def render_json(result):
    """Render a structured JSON report for programmatic use."""
    summary = build_summary(result)
    data = {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "start_input": result.start_input,
            "end_input": result.end_input,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": result.stations,
            "segments": [
                {
                    "line": seg.line,
                    "start_station": seg.start_station,
                    "end_station": seg.end_station,
                    "station_count": len(seg.stations),
                    "distance_m": round(seg.distance_m, 2),
                }
                for seg in result.segments
            ],
        },
        "distance": {
            "meters": summary.total_distance_m,
            "kilometers": round(result.distance_m / 1000.0, 3),
        },
        "fare": {"yuan": summary.total_fare_yuan},
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": [
            {
                "station": t.station,
                "from_line": t.from_line,
                "to_line": t.to_line,
                "lines": t.lines,
            }
            for t in result.transfers
        ],
        "involved_lines": result.involved_lines,
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def generate_report(result, fmt="text"):
    """Generate a PathReport in the requested format ('text' or 'json').

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == "text":
        return PathReport(format="text", content=render_text(result))
    if fmt == "json":
        return PathReport(format="json", content=render_json(result))
    raise ValueError(f"Unsupported output format '{fmt}'")


def write_report(report, path):
    """Write a report to a file (UTF-8). Parent directories are created if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
