"""
Path visualisation, summary generation and report export.

Produces console text and JSON reports for a computed Route, and appends
query results to an output file when requested.
"""

import json
from dataclasses import dataclass
from typing import Optional

from fare_calculator import calculate_estimated_time

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report in a given format."""

    format: str
    content: str
    output_file: Optional[str] = None


def build_summary(route, fare_yuan):
    """Build a PathSummary from a route and its fare."""
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare_yuan=int(fare_yuan),
        transfer_count=route.transfer_count,
        estimated_time_minutes=calculate_estimated_time(
            route.total_distance_meters, route.transfer_count),
    )


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def render_text(query, route, summary):
    """Render a human-readable console report."""
    bar = "=" * 56
    max_text = "unlimited" if query.max_transfers is None else str(query.max_transfers)
    lines = [
        bar,
        "Beijing Subway Fare Query Result",
        bar,
        f"Starting station : {query.start_station}",
        f"Ending station   : {query.end_station}",
        f"Query mode       : {query.mode}",
        f"Max transfers    : {max_text}",
        f"Line preference  : {query.line_preference or 'none'}",
        "",
        "Station sequence (end -> start):",
        "  " + " -> ".join(reversed(route.station_names)),
        "",
        "Line segments:",
    ]
    for idx, (line, start, end, hops) in enumerate(route.line_segments(), 1):
        lines.append(f"  {idx}. {line}: {start} -> {end} ({hops} stop(s))")

    lines.append("")
    lines.append(f"Transfers ({summary.transfer_count}):")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  - At {transfer.station_name}: "
                         f"{transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("  No transfers required")

    lines.extend([
        "",
        f"Lines involved   : {', '.join(route.lines_involved)}",
        f"Total distance   : {format_distance(summary.total_distance_meters)}",
        f"Estimated time   : {summary.estimated_time_minutes:.1f} min",
        f"Transfer count   : {summary.transfer_count}",
        f"Fare: {summary.total_fare_yuan} yuan",
        bar,
    ])
    return "\n".join(lines)


def render_json(query, route, summary):
    """Render the query result as an indented JSON document."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.station_names,
        "distance_meters": round(summary.total_distance_meters, 2),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines_involved": route.lines_involved,
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {"line": line, "start": start, "end": end, "stops": hops}
            for line, start, end, hops in route.line_segments()
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(query, route, summary, fmt=FORMAT_TEXT):
    """Build a Report in the requested format ('text' or 'json')."""
    if fmt == FORMAT_TEXT:
        content = render_text(query, route, summary)
    elif fmt == FORMAT_JSON:
        content = render_json(query, route, summary)
    else:
        raise ValueError(f"Unsupported format '{fmt}'")
    return Report(format=fmt, content=content)


def write_report(report, output_file):
    """
    Append a report to output_file.

    JSON reports are written as one compact object per line (JSON Lines),
    so that repeated queries in one session remain parseable.
    """
    if not output_file:
        return
    content = report.content
    if report.format == FORMAT_JSON:
        content = json.dumps(json.loads(content), ensure_ascii=False)
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(content + "\n")
    report.output_file = output_file
