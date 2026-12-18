"""Path visualisation, summary generation and report export."""

import json
import os

BAR = "=" * 60


def format_distance(meters):
    """Format a distance in metres and kilometres, e.g. ``12,345 m (12.35 km)``."""
    value = int(round(meters))
    return f"{value:,} m ({value / 1000:.2f} km)"


def summarize_path(result):
    """Return a concise summary dictionary for a route result."""
    distance = int(round(result.distance_m))
    return {
        "total_distance_m": distance,
        "total_distance_km": round(distance / 1000, 3),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
        "station_count": len(result.stations),
    }


def build_report_data(result):
    """Build the structured (JSON-serialisable) representation of a route."""
    summary = summarize_path(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": list(result.stations),
        "distance": {
            "meters": summary["total_distance_m"],
            "kilometers": summary["total_distance_km"],
        },
        "fare_yuan": result.fare,
        "estimated_time_min": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg["line"],
                "from": seg["from"],
                "to": seg["to"],
                "station_count": len(seg["stations"]),
                "distance_m": int(round(seg["distance_m"])),
                "stations": list(seg["stations"]),
            }
            for seg in result.segments
        ],
        "transfers": [dict(t) for t in result.transfers],
        "summary": summary,
    }


def format_text_report(result):
    """Return a human-readable console report for a route result."""
    lines = []
    lines.append(BAR)
    lines.append("Beijing Subway Route Report")
    lines.append(BAR)
    lines.append(f"From: {result.start}")
    lines.append(f"To: {result.end}")
    lines.append(f"Query mode: {result.mode}")
    max_text = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    lines.append(f"Max transfers: {max_text}")
    lines.append(f"Line preference: {result.line_preference or 'none'}")
    lines.append("")

    lines.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, 1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")

    lines.append("Line segments:")
    for seg in result.segments:
        lines.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({len(seg['stations'])} stations, {format_distance(seg['distance_m'])})"
        )
    lines.append("")

    if result.transfers:
        lines.append(f"Transfer stations ({len(result.transfers)}):")
        for transfer in result.transfers:
            lines.append(
                f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        lines.append("Transfer stations: none")
    lines.append(f"Lines involved: {', '.join(result.lines)}")
    lines.append("")

    lines.append(f"Total distance: {format_distance(result.distance_m)}")
    lines.append(f"Transfers: {result.transfer_count}")
    lines.append(f"Estimated travel time: {result.estimated_time_min:.1f} min")
    lines.append(f"Fare: {result.fare} yuan")
    lines.append(BAR)
    return "\n".join(lines)


def format_json_report(result, indent=2):
    """Return the JSON representation of a route result.

    Pass ``indent=None`` for a compact single-line JSON document.
    """
    return json.dumps(build_report_data(result), ensure_ascii=False, indent=indent)


def write_report(text, path, append=True):
    """Write report text to a file, creating parent directories if needed.

    Args:
        text: content to write.
        path: destination file path.
        append: append to the file if True, otherwise overwrite it.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")
