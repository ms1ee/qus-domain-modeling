"""Path visualization and report export (console text and JSON)."""

import json
from typing import Any, Dict

from models import Path, Query, Report

SUPPORTED_FORMATS = ("text", "json")
RULE = "-" * 60


def build_summary(path: Path) -> Dict[str, Any]:
    """Extract the key figures of a path into a dictionary."""
    return {
        "total_distance_meters": round(path.total_distance_meters, 2),
        "total_distance_km": round(path.total_distance_meters / 1000.0, 3),
        "fare_yuan": path.fare_yuan,
        "transfer_count": path.transfer_count,
        "estimated_time_minutes": round(path.estimated_time_minutes, 2),
        "station_count": len(path.station_sequence),
        "involved_lines": list(path.involved_lines),
    }


def format_text(query: Query, path: Path) -> str:
    """Render a human readable console report."""
    max_transfers = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    out = [
        "=" * 60,
        "Beijing Subway Fare Query Result",
        "=" * 60,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Query mode       : {query.mode}",
        f"Max transfers    : {max_transfers}",
        f"Line preference  : {query.line_preference or 'none'}",
        RULE,
        f"Stations passed  : {len(path.station_sequence)}",
        f"Total distance   : {path.total_distance_meters:.0f} m "
        f"({path.total_distance_meters / 1000.0:.2f} km)",
        f"Transfers        : {path.transfer_count}",
        f"Involved lines   : {', '.join(path.involved_lines) or '-'}",
        f"Estimated time   : {path.estimated_time_minutes:.1f} min",
        RULE,
        "Route by line segment:",
    ]
    for index, segment in enumerate(path.segments, 1):
        stops = len(segment.stations) - 1
        out.append(
            f"  {index}. [{segment.line}] {segment.stations[0]} -> "
            f"{segment.stations[-1]} ({stops} stop{'s' if stops != 1 else ''})"
        )
        out.append("     " + " -> ".join(segment.stations))
    out.append(RULE)
    if path.transfers:
        out.append("Transfer stations:")
        for transfer in path.transfers:
            out.append(f"  * {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("Transfer stations: none")
    out.append(RULE)
    out.append("Station sequence:")
    out.append("  " + " -> ".join(path.station_sequence))
    out.append(RULE)
    out.append(f"Fare: {path.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(query: Query, path: Path) -> str:
    """Render the query and result as a JSON document for programmatic use."""
    summary = build_summary(path)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(path.station_sequence),
        "distance_meters": summary["total_distance_meters"],
        "distance_km": summary["total_distance_km"],
        "fare_yuan": summary["fare_yuan"],
        "estimated_time_minutes": summary["estimated_time_minutes"],
        "transfer_count": summary["transfer_count"],
        "involved_lines": summary["involved_lines"],
        "segments": [
            {"line": segment.line, "stations": list(segment.stations)}
            for segment in path.segments
        ],
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in path.transfers
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(query: Query, path: Path, fmt: str = "text") -> Report:
    """Generate a report in the requested format ('text' or 'json')."""
    if fmt == "text":
        return Report(format="text", content=format_text(query, path))
    if fmt == "json":
        return Report(format="json", content=format_json(query, path))
    raise ValueError(f"Unsupported output format '{fmt}'. Use one of: {', '.join(SUPPORTED_FORMATS)}")
