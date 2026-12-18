"""Rendering of query results: console text, JSON and path summaries."""

import json
from typing import Any, Dict

try:
    from .query_service import QueryResult
except ImportError:
    from query_service import QueryResult


def format_distance(distance_m: int) -> str:
    """Format distance: meters for short trips, meters plus kilometers for longer trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m} m ({distance_m / 1000:.2f} km)"


def build_summary(result: QueryResult) -> Dict[str, Any]:
    """Extract key path information: distance (m), fare, transfers and estimated time."""
    return {
        "total_distance_m": result.distance,
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 1),
    }


def text_report(result: QueryResult) -> str:
    """Render a human-readable console report."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {result.start_station}    To: {result.end_station}")
    max_t = "none" if result.max_transfers is None else str(result.max_transfers)
    pref = result.line_preference or "none"
    out.append(f"Mode: {result.mode} | Max transfers: {max_t} | Line preference: {pref}")
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append("")

    out.append("Station sequence (from end to start):")
    for i, name in enumerate(result.station_names_end_to_start(), 1):
        out.append(f"  {i:>3}. {name}")
    out.append("")

    out.append("Route segments (start -> end):")
    for line, stations in result.segments:
        out.append(f"  [{line}] " + " -> ".join(stations))
    out.append("")

    out.append("Transfer stations:")
    if result.transfer_details:
        for name, from_line, to_line in result.transfer_details:
            out.append(f"  - {name}: {from_line} -> {to_line}")
    else:
        out.append("  None (no transfer required)")
    out.append("Lines involved: " + ", ".join(result.lines_involved))
    out.append("")

    out.append(f"Total distance: {format_distance(result.distance)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated travel time: {result.estimated_time:.1f} minutes")
    out.append(f"Fare: {result.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def build_json_report(result: QueryResult) -> Dict[str, Any]:
    """Build a structured, JSON-serialisable representation of a query result.

    The ``path`` field lists stations in travel order (start -> end).
    """
    return {
        "query": {
            "start": result.start_input,
            "end": result.end_input,
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": list(result.station_names),
        "distance": {
            "meters": result.distance,
            "kilometers": round(result.distance / 1000.0, 2),
        },
        "fare": result.fare,
        "fare_text": f"Fare: {result.fare} yuan",
        "estimated_time_minutes": round(result.estimated_time, 1),
        "transfer_count": result.transfer_count,
        "transfer_stations": [
            {"station": name, "from_line": f, "to_line": t}
            for name, f, t in result.transfer_details
        ],
        "lines": list(result.lines_involved),
        "segments": [{"line": line, "stations": st} for line, st in result.segments],
        "summary": build_summary(result),
        "notes": list(result.notes),
    }


def render_report(result: QueryResult, fmt: str, indent: bool = True) -> str:
    """Render a result in ``text`` or ``json`` format."""
    if fmt == "json":
        return json.dumps(build_json_report(result), ensure_ascii=False, indent=2 if indent else None)
    return text_report(result)
