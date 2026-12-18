"""Rendering of query results as console text or structured JSON."""

import json
from dataclasses import dataclass

FORMAT_TEXT = "text"
FORMAT_JSON = "json"

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


@dataclass
class QueryInfo:
    """Information about the user query that produced a route."""
    start_station: str
    end_station: str
    mode: str
    timestamp: str


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: the rendered string.
        data: structured dict with the same information (used for JSON export).
    """
    format: str
    content: str
    data: dict


def to_json_dict(query, route, summary):
    """Build the structured representation of a query result."""
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "timestamp": query.timestamp,
        },
        "path": list(route.station_sequence),
        "distance": {
            "meters": round(route.total_distance, 1),
            "kilometers": summary.total_distance_km,
        },
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "involved_lines": list(route.involved_lines),
        "segments": [
            {
                "line": seg.line_name,
                "start_station": seg.start_station,
                "end_station": seg.end_station,
                "stop_count": seg.stop_count,
                "distance_meters": round(seg.distance, 1),
            }
            for seg in route.segments
        ],
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
    }


def to_text(query, route, summary):
    """Render a human-readable console report."""
    rule = "=" * 60
    thin = "-" * 60
    lines = [
        rule,
        "Beijing Subway Fare Query",
        rule,
        f"Query time : {query.timestamp}",
        f"From       : {query.start_station}",
        f"To         : {query.end_station}",
        f"Mode       : {MODE_LABELS.get(query.mode, query.mode)}",
        thin,
        f"Route ({len(route.station_sequence)} stations):",
    ]
    for index, name in enumerate(route.station_sequence, start=1):
        lines.append(f"  {index:>3}. {name}")

    lines.append(thin)
    lines.append("Segments:")
    if not route.segments:
        lines.append("  (no travel required)")
    for seg in route.segments:
        lines.append(
            f"  [{seg.line_name}] {seg.start_station} -> {seg.end_station} "
            f"({seg.stop_count} stops, {seg.distance / 1000.0:.2f} km)"
        )

    lines.append(thin)
    lines.append("Transfers:")
    if not route.transfers:
        lines.append("  (none)")
    for transfer in route.transfers:
        lines.append(f"  At {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")

    lines.append(thin)
    lines.append(f"Total distance : {route.total_distance:.0f} m ({summary.total_distance_km:.2f} km)")
    lines.append(f"Transfers      : {summary.transfer_count}")
    lines.append(f"Estimated time : {summary.estimated_time_minutes:.1f} min")
    lines.append(f"Lines involved : {', '.join(route.involved_lines) if route.involved_lines else '-'}")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append(rule)
    return "\n".join(lines)


def render_report(query, route, summary, fmt=FORMAT_TEXT):
    """Render a query result in the requested format.

    Args:
        fmt: "text" or "json".

    Returns:
        Report
    """
    data = to_json_dict(query, route, summary)
    if fmt == FORMAT_TEXT:
        return Report(FORMAT_TEXT, to_text(query, route, summary), data)
    if fmt == FORMAT_JSON:
        return Report(FORMAT_JSON, json.dumps(data, ensure_ascii=False, indent=2), data)
    raise ValueError(f"unsupported output format '{fmt}'")
