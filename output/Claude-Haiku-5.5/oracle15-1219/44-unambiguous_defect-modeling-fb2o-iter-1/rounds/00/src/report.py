"""Report generation: console text, JSON output, summaries and file export."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

from models import Path, RouteQuery

SUPPORTED_FORMATS = ("text", "json")


def summarize_path(path: Path) -> Dict[str, Any]:
    """Return the key figures of a path: distance, fare, transfers and time."""
    return {
        "total_distance_meters": round(path.total_distance_meters, 2),
        "total_distance_km": round(path.total_distance_meters / 1000.0, 3),
        "total_fare": path.total_fare,
        "transfer_count": path.transfer_count,
        "estimated_time_minutes": round(path.estimated_time_minutes, 2),
    }


def format_text(query: RouteQuery, path: Path) -> str:
    """Render a human-readable console report."""
    rule = "-" * 60
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    preference = ", ".join(query.line_preference) if query.line_preference else "none"
    km = path.total_distance_meters / 1000.0

    out = [
        "Beijing Subway Fare Query Result",
        rule,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Query mode       : {query.mode}",
        f"Max transfers    : {max_text}",
        f"Line preference  : {preference}",
        rule,
        "Line segments:",
    ]
    for index, (line, stations) in enumerate(path.segments, start=1):
        out.append(
            f"  {index}. {line}: {' -> '.join(stations)} ({len(stations)} stations)"
        )

    out.append("Transfer stations:")
    if path.transfers:
        for transfer in path.transfers:
            out.append(
                f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("  none")

    out.append(rule)
    out.append(f"Complete station sequence ({len(path.station_sequence)} stations):")
    out.append("  " + " -> ".join(path.station_sequence))
    out.append(rule)
    out.append(
        f"Total distance   : {path.total_distance_meters:.0f} m ({km:.2f} km)"
    )
    out.append(f"Transfers        : {path.transfer_count}")
    out.append(f"Lines involved   : {', '.join(path.lines)}")
    out.append(f"Estimated time   : {path.estimated_time_minutes:.0f} minutes")
    out.append(f"Fare: {path.total_fare} yuan")
    return "\n".join(out)


def format_json(query: RouteQuery, path: Path) -> str:
    """Render the query result as a JSON document for programmatic use."""
    document = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": list(query.line_preference),
        },
        "path": {
            "station_sequence": list(path.station_sequence),
            "segments": [
                {"line": line, "stations": list(stations)}
                for line, stations in path.segments
            ],
        },
        "distance_meters": round(path.total_distance_meters, 2),
        "distance_km": round(path.total_distance_meters / 1000.0, 3),
        "fare": path.total_fare,
        "estimated_time_minutes": round(path.estimated_time_minutes, 2),
        "transfer_count": path.transfer_count,
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in path.transfers
        ],
        "lines": list(path.lines),
        "summary": summarize_path(path),
    }
    return json.dumps(document, ensure_ascii=False, indent=2)


def format_report(query: RouteQuery, path: Path, fmt: str = "text") -> str:
    """Render the report in the requested format (``text`` or ``json``)."""
    if fmt == "text":
        return format_text(query, path)
    if fmt == "json":
        return format_json(query, path)
    raise ValueError(f"Unsupported format '{fmt}', expected one of: {', '.join(SUPPORTED_FORMATS)}")


def write_report(content: str, output_file: str) -> str:
    """Write report content to ``output_file`` (UTF-8) and return the path."""
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
    return output_file
