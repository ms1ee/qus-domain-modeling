"""Rendering of path results as console text, JSON, and files."""

import json
import os

from models import PathReport


def _max_transfers_text(query):
    return "unlimited" if query.max_transfers is None else str(query.max_transfers)


def render_text(query, route, summary):
    """Render a human readable console report."""
    rule = "=" * 60
    lines = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"From: {query.start_station}",
        f"To:   {query.end_station}",
        f"Mode: {query.mode}",
        f"Max transfers: {_max_transfers_text(query)}",
        f"Line preference: {query.line_preference or 'none'}",
        "",
        f"Station sequence ({len(route.station_sequence)} stations):",
    ]
    for index, name in enumerate(route.station_sequence, start=1):
        marker = ""
        if any(t.station_name == name for t in route.transfers):
            marker = "  [transfer]"
        lines.append(f"  {index:>3}. {name}{marker}")

    lines.append("")
    lines.append("Line segments:")
    if route.segments:
        for segment in route.segments:
            lines.append(
                f"  [{segment.line_name}] {segment.station_count} stations, {segment.distance_m:.0f} m"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("Transfer stations:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  - {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
    else:
        lines.append("  No transfers required")
    lines.append(f"Involved lines: {', '.join(route.involved_lines) if route.involved_lines else 'none'}")

    lines.append("")
    lines.append(f"Total distance: {route.total_distance_m:.0f} m ({summary.total_distance_km:.2f} km)")
    lines.append(f"Transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append(rule)
    return "\n".join(lines)


def render_json(query, route, summary):
    """Render the result as a JSON document for programmatic use."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.station_sequence,
        "distance_meters": route.total_distance_m,
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "involved_lines": route.involved_lines,
        "segments": [
            {
                "line": segment.line_name,
                "distance_meters": segment.distance_m,
                "station_count": segment.station_count,
            }
            for segment in route.segments
        ],
        "transfers": [
            {
                "station": transfer.station_name,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(query, route, summary, fmt="text"):
    """Render a PathReport in the requested format ('text' or 'json')."""
    if fmt == "json":
        content = render_json(query, route, summary)
    elif fmt == "text":
        content = render_text(query, route, summary)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return PathReport(format=fmt, content=content, output_file=None)


def write_report(report, path=None):
    """Write a report's content to a file (defaults to report.output_file).

    Returns:
        str: The path written to.

    Raises:
        ValueError: If no output path is available.
        OSError: If the file cannot be written.
    """
    target = path or report.output_file
    if not target:
        raise ValueError("No output file specified")
    directory = os.path.dirname(os.path.abspath(target))
    os.makedirs(directory, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n")
    return target
