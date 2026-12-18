"""Rendering of query results into console text or JSON reports."""
import json
from dataclasses import dataclass

from query import QueryResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: ``text`` or ``json``.
        content: The rendered content.
    """

    format: str
    content: str


def format_distance(meters):
    """Format a distance showing both units.

    Short distances (< 1000 m) are shown primarily in meters, longer ones
    primarily in kilometers; the other unit is shown in parentheses.
    """
    km = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def render_text(result: QueryResult) -> str:
    """Render a query result as human-readable console text."""
    rule = "=" * 64
    out = [
        rule,
        f"Route query: {result.start_station} -> {result.end_station}",
        f"Query time: {result.timestamp}",
        f"Mode: {result.mode}",
        f"Max transfers: {result.max_transfers if result.max_transfers is not None else 'unlimited'}",
        f"Line preference: {result.line_preference or 'none'}",
        "-" * 64,
        "Route details (line segments):",
    ]
    for index, seg in enumerate(result.segments, 1):
        out.append(f"  [{index}] {seg['line']}: {' -> '.join(seg['stations'])}")

    out.append("")
    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, 1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Transfers:")
    if result.transfers:
        for t in result.transfers:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  No transfers required")
    out.append(f"Lines involved: {', '.join(result.lines)}")

    out.append("")
    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_minutes:.0f} min")
    out.append(f"Fare: {result.fare_yuan} yuan")
    out.append(rule)
    return "\n".join(out)


def result_to_dict(result: QueryResult) -> dict:
    """Convert a query result into a JSON-serialisable dictionary."""
    return {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
            "timestamp": result.timestamp,
        },
        "path": {
            "stations": result.stations,
            "segments": result.segments,
            "transfers": result.transfers,
        },
        "distance": {
            "meters": round(result.distance_m, 1),
            "kilometers": round(result.distance_m / 1000.0, 3),
        },
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": round(result.estimated_time_minutes, 2),
        "transfer_count": result.transfer_count,
        "lines": result.lines,
        "summary": {
            "total_distance_km": round(result.summary.total_distance_km, 3),
            "total_fare_yuan": result.summary.total_fare_yuan,
            "transfer_count": result.summary.transfer_count,
            "estimated_time_minutes": round(result.summary.estimated_time_minutes, 2),
        },
    }


def render_json(result: QueryResult, compact=False) -> str:
    """Render a query result as JSON (indented unless ``compact`` is True)."""
    data = result_to_dict(result)
    if compact:
        return json.dumps(data, ensure_ascii=False)
    return json.dumps(data, ensure_ascii=False, indent=2)


def build_report(result: QueryResult, fmt=FORMAT_TEXT, compact=False) -> Report:
    """Create a ``Report`` in the requested format.

    Raises:
        ValueError: If ``fmt`` is not supported.
    """
    if fmt == FORMAT_TEXT:
        return Report(format=FORMAT_TEXT, content=render_text(result))
    if fmt == FORMAT_JSON:
        return Report(format=FORMAT_JSON, content=render_json(result, compact=compact))
    raise ValueError(f"unsupported output format '{fmt}'")
