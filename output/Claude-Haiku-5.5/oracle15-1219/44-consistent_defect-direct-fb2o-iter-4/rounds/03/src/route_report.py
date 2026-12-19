"""Path visualization and export: console text, JSON and summaries."""

import json
import os

from fare_calculator import Sum_money  # noqa: F401  (kept for reference of fare source)

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract key figures from a route result.

    Returns:
        dict: ``total_distance_m``, ``total_fare``, ``transfer_count`` and
        ``estimated_time_min``.
    """
    return {
        "total_distance_m": result.total_distance,
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 1),
    }


def format_text(result):
    """Render a route result as human-readable console text."""
    out = []
    sep = "=" * 60
    thin = "-" * 60
    out.append(sep)
    out.append(f"Route: {result.start} -> {result.end}")
    out.append(f"Mode: {MODE_LABELS.get(result.mode, result.mode)}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append("Line preference: " + ", ".join(result.preferred_lines))
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append(thin)

    out.append(f"Station sequence (end to start, {len(result.path)} stations):")
    for i, name in enumerate(result.path, 1):
        out.append(f"  {i:>3}. {name}")

    out.append(thin)
    out.append("Line segments (travel order):")
    for i, seg in enumerate(result.segments, 1):
        stops = len(seg["stations"]) - 1
        out.append(f"  {i}. {seg['line']}: {seg['from']} -> {seg['to']} "
                   f"({stops} stops, {format_distance(seg['distance'])})")
        out.append("     stations: " + " -> ".join(seg["stations"]))

    out.append("Transfer details:")
    if not result.transfer_stations:
        out.append("  None (no transfers required)")
    else:
        for i, tr in enumerate(result.transfer_stations, 1):
            out.append(f"  {i}. Transfer at {tr['station']}: "
                       f"{tr['from_line']} -> {tr['to_line']}")
    out.append("Lines involved: " + ", ".join(result.lines))

    out.append(thin)
    out.append(f"Total distance: {format_distance(result.total_distance)}")
    out.append(f"Transfers: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    out.append(sep)
    return "\n".join(out)


def to_json_dict(result):
    """Convert a route result to a JSON-serialisable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": result.path,
        "segments": [
            {
                "line": seg["line"],
                "from": seg["from"],
                "to": seg["to"],
                "stations": seg["stations"],
                "distance_m": int(round(seg["distance"])),
            }
            for seg in result.segments
        ],
        "distance": {
            "meters": result.total_distance,
            "kilometers": round(result.total_distance / 1000.0, 3),
        },
        "fare": result.fare,
        "estimated_time_min": round(result.estimated_time, 1),
        "transfer_count": result.transfer_count,
        "transfer_stations": result.transfer_stations,
        "lines": result.lines,
        "notes": result.notes,
    }


def format_json(result):
    """Render a route result as an indented JSON string."""
    return json.dumps(to_json_dict(result), ensure_ascii=False, indent=2)


def export_report(content, output_file):
    """Write report content to a UTF-8 file, creating parent directories.

    Returns:
        str: Absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    path = os.path.abspath(output_file)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
    return path
