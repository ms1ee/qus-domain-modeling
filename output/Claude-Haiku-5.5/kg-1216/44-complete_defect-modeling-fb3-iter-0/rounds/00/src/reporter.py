"""Rendering of route results as console text or JSON, and export to files."""

import json
import os
from datetime import datetime

import planner

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers (both values)."""
    km = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def format_text(result):
    """Render the route as human-readable console text."""
    summary = planner.summarize(result)
    rule = "=" * 60
    lines = [
        rule,
        "Beijing Subway Fare Query Report",
        rule,
        f"Start station : {result.start}",
        f"End station   : {result.end}",
        f"Mode          : {result.mode}",
    ]
    if result.max_transfers is not None:
        lines.append(f"Max transfers : {result.max_transfers}")
    if result.preferred_lines:
        lines.append(f"Preferred     : {', '.join(result.preferred_lines)}")

    lines.append("")
    lines.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, 1):
        marker = ""
        if index - 1 > 0 and index - 1 < len(result.stations) - 1:
            pass
        lines.append(f"  {index:>3}. {name}{marker}")

    lines.append("")
    lines.append("Route segments:")
    if result.segments:
        for segment in result.segments:
            lines.append(
                f"  [{segment.line}] {' -> '.join(segment.stations)} "
                f"({segment.edge_count} section(s))"
            )
    else:
        lines.append("  (no travel required)")

    lines.append("")
    lines.append(f"Total distance: {format_distance(result.total_distance_m)}")
    lines.append(f"Transfers: {result.transfer_count}")
    if result.transfers:
        lines.append("Transfer details:")
        for transfer in result.transfers:
            lines.append(
                f"  - At {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    lines.append(f"Lines involved: {', '.join(result.involved_lines) or '-'}")
    lines.append(f"Estimated travel time: {summary.estimated_minutes:.1f} min")
    lines.append("")
    lines.append(f"Fare: {result.fare_yuan} yuan")
    lines.append(rule)
    return "\n".join(lines)


def build_json_document(result):
    """Build the JSON-serialisable dict describing a route."""
    summary = planner.summarize(result)
    return {
        "query": {
            "start_station": result.start,
            "end_station": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "preferred_lines": result.preferred_lines,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        },
        "path": list(result.stations),
        "distance": {
            "meters": round(result.total_distance_m, 1),
            "kilometers": round(result.total_distance_m / 1000.0, 3),
        },
        "fare_yuan": result.fare_yuan,
        "estimated_minutes": round(result.estimated_minutes, 1),
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "involved_lines": list(result.involved_lines),
        "segments": [
            {"line": seg.line, "stations": list(seg.stations)} for seg in result.segments
        ],
        "summary": {
            "total_distance_km": round(summary.total_distance_km, 3),
            "total_fare_yuan": summary.total_fare_yuan,
            "transfer_count": summary.transfer_count,
            "estimated_minutes": round(summary.estimated_minutes, 1),
        },
    }


def format_json(result):
    """Render the route as an indented JSON document."""
    return json.dumps(build_json_document(result), ensure_ascii=False, indent=2)


def render_report(result, output_format=FORMAT_TEXT):
    """Render a route in the requested format ('text' or 'json')."""
    if output_format == FORMAT_JSON:
        return format_json(result)
    if output_format == FORMAT_TEXT:
        return format_text(result)
    raise ValueError(f"Unsupported output format '{output_format}'")


def write_report(content, output_file):
    """Append a rendered report to a file, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    try:
        os.makedirs(directory, exist_ok=True)
        with open(output_file, "a", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except OSError as exc:
        raise OSError(f"Cannot write report to '{output_file}': {exc}") from exc
