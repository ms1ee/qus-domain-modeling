"""Path visualization, summary generation and report export."""

import json
import os
from dataclasses import dataclass

from fare_calculator import Sum_money


@dataclass
class Summary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


def build_summary(route):
    """Create a ``Summary`` for a route, including the fare."""
    return Summary(
        total_distance_km=route.total_distance_meters / 1000.0,
        total_fare_yuan=Sum_money(route.total_distance_meters),
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.3f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(query, route, summary):
    """Render a console-formatted report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * 60)
    lines.append(f"Start station : {query.start_station}")
    lines.append(f"End station   : {query.end_station}")
    lines.append(f"Query mode    : {query.mode}")
    lines.append(f"Query time    : {query.timestamp.isoformat(timespec='seconds')}")
    lines.append("")
    lines.append(f"Route ({len(route.station_sequence)} stations):")
    lines.append("  " + " -> ".join(route.station_sequence))
    lines.append("")
    lines.append("Line segments:")
    for segment in route.segments:
        lines.append(f"  [{segment.line}] " + " -> ".join(segment.stations))
    lines.append("")
    if route.transfers:
        lines.append("Transfers:")
        for transfer in route.transfers:
            lines.append(
                f"  At {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("Transfers: none")
    lines.append(f"Lines involved: {', '.join(route.lines_involved)}")
    lines.append("")
    lines.append(f"Total distance : {format_distance(route.total_distance_meters)}")
    lines.append(f"Transfer count : {summary.transfer_count}")
    lines.append(f"Estimated time : {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_json(query, route, summary):
    """Render a structured JSON report for programmatic use."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(summary.total_distance_km, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": route.lines_involved,
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
        "segments": [
            {"line": s.line, "stations": list(s.stations)} for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render(query, route, summary, fmt="text"):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(query, route, summary)
    if fmt == "text":
        return format_text(query, route, summary)
    raise ValueError(f"Unsupported output format: {fmt}")


def write_report(content, path):
    """Write report content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
        handle.write("\n")
    return path
