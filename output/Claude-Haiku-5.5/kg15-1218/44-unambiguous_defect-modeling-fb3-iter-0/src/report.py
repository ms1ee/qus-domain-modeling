"""
Path summary generation and report formatting (console text, JSON, file export).
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route."""
    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report."""
    format: str
    content: str
    output_file_path: Optional[str] = None


def summarize(route):
    """Compute distance, fare, transfers and estimated time for a route."""
    distance = route.total_distance_meters
    fare = Sum_money(distance)
    minutes = calculate_estimated_time(distance, route.transfer_count)
    return PathSummary(
        total_distance_km=round(distance / 1000.0, 3),
        total_fare_yuan=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=round(minutes, 2),
    )


def format_text(route, summary):
    """Render a human-readable console report."""
    out = []
    out.append(f"Route: {route.start_name} -> {route.end_name}")
    out.append(f"Mode: {route.mode}")
    out.append(f"Stations ({len(route.station_sequence)}): " + " -> ".join(route.station_sequence))
    out.append("Line segments:")
    for index, segment in enumerate(route.segments, 1):
        stops = len(segment.station_names) - 1
        out.append(f"  {index}. [{segment.line_name}] {segment.station_names[0]} -> "
                   f"{segment.station_names[-1]} ({stops} stops)")
    if route.transfers:
        out.append("Transfer stations:")
        for transfer in route.transfers:
            out.append(f"  - {transfer.station_name}: {' / '.join(transfer.line_names)}")
    else:
        out.append("Transfer stations: none")
    meters = route.total_distance_meters
    out.append(f"Total distance: {meters:.0f} m ({meters / 1000.0:.2f} km)")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    return "\n".join(out)


def format_json(route, summary, timestamp=None):
    """Render the route as a structured JSON document."""
    payload = {
        "query": {
            "start": route.start_name,
            "end": route.end_name,
            "mode": route.mode,
            "timestamp": timestamp or datetime.now().isoformat(timespec="seconds"),
        },
        "path": route.station_sequence,
        "distance_meters": round(route.total_distance_meters, 1),
        "distance_km": summary.total_distance_km,
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": route.involved_lines,
        "transfers": [{"station": t.station_name, "lines": t.line_names} for t in route.transfers],
        "segments": [{
            "line": s.line_name,
            "from": s.station_names[0],
            "to": s.station_names[-1],
            "stations": s.station_names,
        } for s in route.segments],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(route, summary, fmt):
    """Create a Report in the requested format ('text' or 'json')."""
    if fmt == "text":
        content = format_text(route, summary)
    elif fmt == "json":
        content = format_json(route, summary)
    else:
        raise ValueError(f"Unsupported format '{fmt}'; choose from {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, content=content)


def write_report_file(path, content, append=False):
    """Write report content to ``path``, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
