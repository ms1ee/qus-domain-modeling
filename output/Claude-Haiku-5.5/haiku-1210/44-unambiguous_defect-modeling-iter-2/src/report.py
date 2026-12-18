"""Rendering and export of path query results.

Supports a human-readable console text format and a structured JSON format.
"""

import json
import os

from query import Path


def _transfer_stations(path: Path):
    return {transfer.station_name for transfer in path.transfers}


def format_text(path: Path) -> str:
    """Render a path result as console-formatted text."""
    transfer_names = _transfer_stations(path)
    max_text = str(path.max_transfers) if path.max_transfers is not None else "unlimited"
    lines = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"From:            {path.start}",
        f"To:              {path.end}",
        f"Mode:            {path.mode}",
        f"Max transfers:   {max_text}",
        f"Line preference: {path.line_preference or 'none'}",
        "-" * 60,
        f"Route ({len(path.station_names)} stations):",
    ]
    for index, name in enumerate(path.station_names, start=1):
        marker = "  [transfer]" if name in transfer_names else ""
        lines.append(f"  {index:>3}. {name}{marker}")

    lines.append("-" * 60)
    lines.append("Line segments:")
    if not path.segments:
        lines.append("  (no travel required)")
    for index, segment in enumerate(path.segments, start=1):
        lines.append(
            f"  {index}. [{segment.line}] {segment.from_station} -> {segment.to_station} "
            f"({segment.stop_count} stop(s), {segment.distance_m / 1000.0:.2f} km)")

    lines.append("Transfers:")
    if not path.transfers:
        lines.append("  none")
    for transfer in path.transfers:
        lines.append(
            f"  - at {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")

    lines.append("-" * 60)
    lines.append(
        f"Total distance:  {path.total_distance_m:.0f} m "
        f"({path.total_distance_km:.2f} km)")
    lines.append(f"Transfers:       {path.transfer_count}")
    lines.append(f"Lines involved:  {', '.join(path.involved_lines) or 'none'}")
    lines.append(f"Estimated time:  {path.estimated_time_min:.1f} min")
    lines.append(f"Fare: {path.fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def path_to_dict(path: Path) -> dict:
    """Convert a path result to a JSON-serializable dictionary."""
    return {
        "query": {
            "start_station": path.start,
            "end_station": path.end,
            "mode": path.mode,
            "max_transfers": path.max_transfers,
            "line_preference": path.line_preference,
        },
        "path": list(path.station_names),
        "distance": {
            "meters": round(path.total_distance_m, 1),
            "kilometers": round(path.total_distance_km, 3),
        },
        "fare": path.fare,
        "estimated_time_minutes": path.estimated_time_min,
        "transfer_count": path.transfer_count,
        "involved_lines": path.involved_lines,
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in path.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "from_station": s.from_station,
                "to_station": s.to_station,
                "stop_count": s.stop_count,
                "distance_meters": round(s.distance_m, 1),
            }
            for s in path.segments
        ],
    }


def format_json(path: Path) -> str:
    """Render a path result as an indented JSON document."""
    return json.dumps(path_to_dict(path), ensure_ascii=False, indent=2)


def write_report(content: str, output_file: str) -> str:
    """Write report content to a file (UTF-8), creating parent directories.

    Returns:
        The output file path.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return output_file
