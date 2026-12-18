"""Path visualization and export.

Produces console text and JSON reports from a ``Path`` and optional query
information, and writes reports to files.
"""

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from models import Path
from trip_planner import Query

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report ready for console output or file export."""

    format: str
    output_file: Optional[str]
    content: str
    fare: int


def summarize_path(path: Path) -> Dict[str, Any]:
    """Extract key figures from a path."""
    distance_m = round(path.total_distance, 2)
    return {
        "total_distance_m": distance_m,
        "total_distance_km": round(path.total_distance / 1000.0, 2),
        "fare": path.fare,
        "transfer_count": path.transfer_count,
        "estimated_time_min": path.estimated_time,
    }


def _format_distance(meters: float) -> str:
    """Show distance in both meters and kilometers."""
    shown_m = int(round(meters))
    return f"{shown_m} m ({meters / 1000.0:.2f} km)"


def _query_mode_label(query: Optional[Query]) -> str:
    return query.mode if query is not None else "comprehensive"


def format_text(path: Path, query: Optional[Query] = None) -> str:
    """Render a console-friendly text report."""
    rule = "=" * 60
    lines = [rule, "Beijing Subway Fare Report", rule]
    lines.append(f"Route: {path.stations[0].name} -> {path.stations[-1].name}")
    lines.append(f"Query mode: {_query_mode_label(query)}")
    if query is not None and query.max_transfers is not None:
        lines.append(f"Max transfers: {query.max_transfers}")
    if query is not None and query.line_preference:
        lines.append(f"Line preference: {query.line_preference}")
    lines.append("")

    lines.append(f"Stations ({len(path.stations)}):")
    lines.append("  " + " -> ".join(path.station_names))
    lines.append("")

    lines.append("Line segments:")
    for line, segment_stations in path.segments:
        lines.append(f"  [{line}] " + " -> ".join(segment_stations))
    lines.append("")

    lines.append("Transfers:")
    if path.transfers:
        for transfer in path.transfers:
            lines.append(
                f"  - Transfer at {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("  No transfers required")
    lines.append("")

    lines.append(f"Lines involved: {', '.join(path.involved_lines)}")
    lines.append(f"Total distance: {_format_distance(path.total_distance)}")
    lines.append(f"Transfer count: {path.transfer_count}")
    lines.append(f"Estimated time: {path.estimated_time:.2f} min")
    lines.append(f"Fare: {path.fare} yuan")
    lines.append(rule)
    return "\n".join(lines)


def format_json(path: Path, query: Optional[Query] = None) -> str:
    """Render a structured JSON report for programmatic use."""
    summary = summarize_path(path)
    payload = {
        "query": {
            "start": path.stations[0].name,
            "end": path.stations[-1].name,
            "mode": _query_mode_label(query),
            "max_transfers": query.max_transfers if query is not None else None,
            "line_preference": (query.line_preference or None) if query is not None else None,
        },
        "path": path.station_names,
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare": path.fare,
        "estimated_time_min": path.estimated_time,
        "transfer_count": path.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in path.transfers
        ],
        "involved_lines": list(path.involved_lines),
        "segments": [
            {"line": line, "stations": list(stations)} for line, stations in path.segments
        ],
        "summary": summary,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(path: Path, query: Optional[Query], fmt: str,
                 output_file: Optional[str] = None) -> Report:
    """Render a report in the requested format.

    Raises:
        ValueError: if the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        content = format_text(path, query)
    elif fmt == FORMAT_JSON:
        content = format_json(path, query)
    else:
        raise ValueError(f"unsupported format '{fmt}', use one of: {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, output_file=output_file, content=content, fare=path.fare)


def write_report_file(content: str, output_file: str) -> str:
    """Write report content to ``output_file`` (UTF-8) and return its absolute path.

    Raises:
        OSError: if the file cannot be written.
    """
    absolute = os.path.abspath(output_file)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(absolute, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return absolute
