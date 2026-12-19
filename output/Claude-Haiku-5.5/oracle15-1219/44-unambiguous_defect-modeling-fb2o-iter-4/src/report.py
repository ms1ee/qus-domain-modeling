"""Path visualization and export: console text, JSON, and file output."""

import json
import os
from dataclasses import dataclass
from typing import List, Optional

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SEPARATOR_LINE = "=" * 60
SUB_SEPARATOR_LINE = "-" * 60


@dataclass
class Report:
    """A generated report (domain model: Report)."""

    format: str
    content: str
    output_file: Optional[str] = None


def build_segments(station_names, edges):
    """Group consecutive stations by the line they are travelled on."""
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({"line": edge.line, "stations": [station_names[index]]})
        segments[-1]["stations"].append(station_names[index + 1])
    return segments


def summarize(result) -> dict:
    """Extract key figures of a route: distance, fare, transfers, time."""
    meters = float(result.total_distance_meters)
    return {
        "total_distance_meters": round(meters, 2),
        "total_distance_km": round(meters / 1000.0, 3),
        "fare_yuan": int(result.fare_yuan),
        "transfer_count": int(result.transfer_count),
        "estimated_time_minutes": round(float(result.estimated_time_minutes), 2),
    }


def build_structured(query, result) -> dict:
    """Build the JSON-serialisable structure of a query report."""
    summary = summarize(result)
    return {
        "query": {
            "start_station": query.start,
            "end_station": query.end,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference or None,
        },
        "path": list(result.station_names),
        "distance_meters": summary["total_distance_meters"],
        "distance_km": summary["total_distance_km"],
        "fare_yuan": summary["fare_yuan"],
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": summary["transfer_count"],
        "lines": list(result.lines),
        "transfer_stations": list(result.transfer_stations),
        "segments": build_segments(result.station_names, result.edges),
    }


def render_text(query, result) -> str:
    """Render the console-formatted report."""
    summary = summarize(result)
    segments = build_segments(result.station_names, result.edges)
    out = [
        SEPARATOR_LINE,
        "Beijing Subway Fare Query",
        SEPARATOR_LINE,
        f"Start station   : {query.start}",
        f"End station     : {query.end}",
        f"Query mode      : {query.mode}",
        f"Max transfers   : {query.max_transfers if query.max_transfers is not None else 'unlimited'}",
        f"Line preference : {query.line_preference or 'none'}",
        SUB_SEPARATOR_LINE,
        f"Station sequence ({len(result.station_names)} stations):",
        "  " + " -> ".join(result.station_names),
        "",
        "Line segments:",
    ]
    for index, segment in enumerate(segments, start=1):
        stops = segment["stations"]
        out.append(
            f"  {index}. [{segment['line']}] {stops[0]} -> {stops[-1]} "
            f"({len(stops) - 1} stops)"
        )
    out.append("")
    out.append("Transfers:")
    if not result.transfer_stations:
        out.append("  None (direct travel)")
    else:
        for item in result.transfer_stations:
            out.append(
                f"  - {item['station']}: {item['from_line']} -> {item['to_line']}"
            )
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(SUB_SEPARATOR_LINE)
    out.append(
        f"Total distance  : {summary['total_distance_meters']:.0f} m "
        f"({summary['total_distance_km']:.2f} km)"
    )
    out.append(f"Transfer count  : {summary['transfer_count']}")
    out.append(f"Estimated time  : {summary['estimated_time_minutes']:.1f} min")
    out.append(f"Fare: {summary['fare_yuan']} yuan")
    out.append(SEPARATOR_LINE)
    return "\n".join(out)


def render_json(query, result) -> str:
    """Render the JSON report."""
    return json.dumps(build_structured(query, result), ensure_ascii=False, indent=2)


def create_report(query, result, fmt=FORMAT_TEXT, output_file=None) -> Report:
    """Create a Report in the requested format."""
    if fmt == FORMAT_JSON:
        content = render_json(query, result)
    elif fmt == FORMAT_TEXT:
        content = render_text(query, result)
    else:
        raise ValueError(f"unsupported report format '{fmt}'")
    return Report(format=fmt, content=content, output_file=output_file)


def write_report(report: Report, path: str) -> str:
    """Write report content to ``path`` (creating parent folders). Returns path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
    report.output_file = path
    return path


__all__: List[str] = [
    "Report",
    "build_segments",
    "summarize",
    "build_structured",
    "render_text",
    "render_json",
    "create_report",
    "write_report",
    "FORMAT_TEXT",
    "FORMAT_JSON",
]
