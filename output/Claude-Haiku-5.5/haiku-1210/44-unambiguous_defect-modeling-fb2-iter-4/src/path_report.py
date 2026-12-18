"""Path summaries and report generation (console text and JSON)."""

import json
import os
from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class PathSummary:
    """Key figures of a computed route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        output_file: Path the report was exported to, or None.
        content: Rendered report content.
    """

    format: str
    output_file: str
    content: str


def summarize_route(route):
    """Build a PathSummary (distance, fare, transfers, estimated time) for a route."""
    distance_m = route.total_distance_m
    return PathSummary(
        total_distance_km=round(distance_m / 1000.0, 3),
        total_fare=Sum_money(distance_m),
        transfer_count=route.transfer_count,
        estimated_time_minutes=calculate_estimated_time(distance_m, route.transfer_count),
    )


def build_segments(route):
    """Split the route into line segments.

    Returns:
        list of (line name, list of station names) tuples. Consecutive segments
        share the transfer station at their boundary.
    """
    if not route.edges:
        return []
    names = route.station_names
    segments = []
    current_line = route.edges[0].line
    stations = [names[0]]
    for i, edge in enumerate(route.edges):
        if edge.line != current_line:
            segments.append((current_line, stations))
            current_line = edge.line
            stations = [names[i]]
        stations.append(names[i + 1])
    segments.append((current_line, stations))
    return segments


def _format_limit(value):
    return "unlimited" if value is None else str(value)


def _format_preference(query):
    prefs = query.get("line_preference") or []
    return ", ".join(prefs) if prefs else "none"


def render_text(query, route, summary):
    """Render a console-formatted report."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Start station   : {query.get('start')}")
    out.append(f"End station     : {query.get('end')}")
    out.append(f"Query mode      : {query.get('mode')}")
    out.append(f"Max transfers   : {_format_limit(query.get('max_transfers'))}")
    out.append(f"Line preference : {_format_preference(query)}")
    out.append("")

    out.append(f"Station sequence ({len(route.station_names)} stations):")
    transfer_names = {t[0] for t in route.transfer_stations}
    for index, name in enumerate(route.station_names, 1):
        marker = "  (transfer)" if name in transfer_names else ""
        out.append(f"  {index:>3}. {name}{marker}")
    out.append("")

    out.append("Line segments:")
    segments = build_segments(route)
    if not segments:
        out.append("  Start and end are the same station.")
    for line, stations in segments:
        out.append(f"  [{line}] {' -> '.join(stations)}")
    out.append("")

    out.append(f"Transfers: {route.transfer_count}")
    for station, from_line, to_line in route.transfer_stations:
        out.append(f"  - {station}: {from_line} -> {to_line}")
    out.append(f"Lines involved: {', '.join(route.involved_lines) if route.involved_lines else 'none'}")
    out.append("")

    out.append(
        f"Total distance: {route.total_distance_m:.0f} m ({summary.total_distance_km:.2f} km)"
    )
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(query, route, summary):
    """Render a JSON document (indented) describing the query and result."""
    payload = {
        "query": {
            "start_station": query.get("start"),
            "end_station": query.get("end"),
            "mode": query.get("mode"),
            "max_transfers": query.get("max_transfers"),
            "line_preference": list(query.get("line_preference") or []),
        },
        "path": list(route.station_names),
        "segments": [
            {"line": line, "stations": stations} for line, stations in build_segments(route)
        ],
        "distance_meters": round(route.total_distance_m, 2),
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "transfers": [
            {"station": s, "from_line": a, "to_line": b} for s, a, b in route.transfer_stations
        ],
        "involved_lines": list(route.involved_lines),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_report(query, route, summary, fmt="text"):
    """Create a PathReport in the requested format ("text" or "json")."""
    if fmt == "json":
        content = render_json(query, route, summary)
    elif fmt == "text":
        content = render_text(query, route, summary)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return PathReport(format=fmt, output_file=None, content=content)


def export_report(report, output_file):
    """Append a report to a file.

    Text reports are appended as blocks. JSON reports are appended as one
    compact JSON object per line (JSON Lines), so repeated queries stay parseable.

    Returns:
        str: The path the report was written to.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    if report.format == "json":
        text = json.dumps(json.loads(report.content), ensure_ascii=False) + "\n"
    else:
        text = report.content + "\n\n"
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(text)
    report.output_file = output_file
    return output_file
