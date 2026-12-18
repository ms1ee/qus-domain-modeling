"""Path visualisation and report export (console text and JSON)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from models import Query, Route
from route_planner import build_summary

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: The rendered report body.
        output_file: Destination file path, or None for console output.
    """

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(meters: float) -> str:
    """Describe a distance in meters for short values and kilometers for long ones.

    Short distances (under 1 km) are shown in meters first, longer ones in
    kilometers first; both units are always shown.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _mode_label(mode: str) -> str:
    labels = {
        "shortest_distance": "shortest distance",
        "least_transfer": "minimum transfers",
        "comprehensive": "comprehensive optimal",
    }
    return labels.get(mode, mode)


def format_text_report(route: Route, query: Query) -> str:
    """Render the route as a human-readable console report."""
    summary = build_summary(route)
    bar = "=" * 64
    out = [
        bar,
        "Beijing Subway Fare Query Result",
        bar,
        f"Start station   : {query.start_station}",
        f"End station     : {query.end_station}",
        f"Query mode      : {_mode_label(query.mode)}",
        f"Max transfers   : {'unlimited' if query.max_transfers is None else query.max_transfers}",
        f"Line preference : {query.line_preference or 'none'}",
        "",
        "Route details:",
    ]
    for index, segment in enumerate(route.segments, start=1):
        out.append(
            f"  Segment {index}: {segment.line_name} | {segment.station_count} stations | "
            f"{format_distance(segment.distance)}")
        out.append("    " + " -> ".join(segment.stations))
        if index <= len(route.transfers):
            transfer = route.transfers[index - 1]
            out.append(f"  -- Transfer at {transfer.station_name}: "
                       f"{transfer.from_line} -> {transfer.to_line}")
    out.append("")
    out.append(f"Station sequence ({len(route.station_names)} stations):")
    out.append("  " + " -> ".join(route.station_names))
    out.append("")
    out.append("Summary:")
    out.append(f"  Total distance : {format_distance(route.total_distance)}")
    out.append(f"  Total distance (km) : {summary.total_distance_km:.2f}")
    out.append(f"  Transfers      : {summary.transfer_count}")
    out.append(f"  Lines involved : {', '.join(route.lines) if route.lines else 'none'}")
    out.append(f"  Estimated time : {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"  Fare: {route.fare} yuan")
    out.append(bar)
    return "\n".join(out)


def build_json_data(route: Route, query: Query) -> Dict[str, Any]:
    """Build the structured (JSON-serialisable) representation of a route."""
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.station_names,
        "distance_m": round(route.total_distance, 2),
        "distance_km": round(route.total_distance / 1000.0, 3),
        "fare": route.fare,
        "estimated_time_minutes": round(route.estimated_time, 2),
        "transfer_count": route.transfer_count,
        "lines": route.lines,
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {
                "line": s.line_name,
                "distance_m": round(s.distance, 2),
                "station_count": s.station_count,
                "stations": s.stations,
            }
            for s in route.segments
        ],
    }


def render_report(route: Route, query: Query, fmt: str) -> Report:
    """Render a route in the requested format.

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == FORMAT_JSON:
        content = json.dumps(build_json_data(route, query), ensure_ascii=False, indent=2)
    elif fmt == FORMAT_TEXT:
        content = format_text_report(route, query)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return Report(format=fmt, content=content)


def write_report(report: Report, path: str) -> None:
    """Write a report to a file (overwrites any existing file).

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
    report.output_file = path
