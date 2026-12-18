"""
Report generation for route results.

Produces console-formatted text and structured JSON, and can append the
generated report to an output file.
"""

import json
import os

from pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers and meters."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _label(raw, station):
    """Station label, noting the official name when the input was matched fuzzily."""
    if raw.strip() == station:
        return station
    return f"{station} (matched from '{raw.strip()}')"


def format_text(result):
    """Build the console-formatted report for a RouteResult."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Route: {_label(result.start_input, result.start_station)} -> "
               f"{_label(result.end_input, result.end_station)}")
    out.append(f"Mode: {MODE_LABELS.get(result.mode, result.mode)}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {result.line_preference}")
    out.append("")

    out.append("Station sequence (end -> start):")
    for index, name in enumerate(reversed(result.stations), start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for segment in result.segments:
        out.append(f"  {segment.line}: {segment.start_station} -> {segment.end_station} "
                   f"({segment.stop_count} section(s), {format_distance(segment.distance_m)})")
    out.append("")

    out.append(f"Total distance: {format_distance(result.total_distance_m)}")
    out.append(f"Number of transfers: {result.transfer_count}")
    if result.transfers:
        out.append("Transfer details:")
        for transfer in result.transfers:
            out.append(f"  - Transfer at {transfer.station}: "
                       f"{transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("Transfer details: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result):
    """Build the structured JSON report for a RouteResult."""
    payload = {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": {
            "stations": list(reversed(result.stations)),
            "segments": [
                {
                    "line": seg.line,
                    "start_station": seg.start_station,
                    "end_station": seg.end_station,
                    "stop_count": seg.stop_count,
                    "distance_m": seg.distance_m,
                }
                for seg in result.segments
            ],
        },
        "distance_m": result.total_distance_m,
        "fare_yuan": result.fare_yuan,
        "estimated_time_min": round(result.estimated_time_min, 2),
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "summary": result.summary(),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_output(content, path):
    """Append a generated report to the output file, creating directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")
