"""Path visualization and report export.

Provides console text output, JSON output for programmatic use, and a Report
object that appends formatted results to an output file.
"""

import json
import os
from dataclasses import dataclass

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SEPARATOR_WIDTH = 60


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def format_text(path, mode, timestamp=None):
    """Render a path as human-readable console text."""
    lines = []
    lines.append("=" * SEPARATOR_WIDTH)
    lines.append("Beijing Subway Fare Query")
    if timestamp:
        lines.append(f"Query time: {timestamp}")
    lines.append(f"Route: {path.station_names[0]} -> {path.station_names[-1]}")
    lines.append(f"Query mode: {mode}")
    lines.append("-" * SEPARATOR_WIDTH)

    lines.append(f"Station sequence ({len(path.station_names)} stations):")
    for index, name in enumerate(path.station_names, 1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")

    lines.append("Line segments:")
    for segment in path.segments():
        lines.append(
            f"  [{segment.line}] {segment.from_station} -> {segment.to_station} "
            f"({len(segment.stations)} stations, {format_distance(segment.distance_m)})"
        )
    lines.append("")

    lines.append("Transfers:")
    if path.transfers:
        for transfer in path.transfers:
            lines.append(
                f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("  None (no transfer required)")
    lines.append("")

    summary = path.summary
    lines.append("Summary:")
    lines.append(f"  Total distance: {format_distance(summary.total_distance_km * 1000)}")
    lines.append(f"  Number of transfers: {summary.transfer_count}")
    lines.append(f"  Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"  Lines involved: {', '.join(path.involved_lines)}")
    lines.append(f"Fare: {path.fare} yuan")
    lines.append("=" * SEPARATOR_WIDTH)
    return "\n".join(lines)


def format_json(path, mode, timestamp=None):
    """Render a path as a JSON document string."""
    payload = {
        "query": {
            "start_station": path.station_names[0],
            "end_station": path.station_names[-1],
            "mode": mode,
            "timestamp": timestamp,
        },
        "path": {
            "stations": list(path.station_names),
            "segments": [
                {
                    "line": seg.line,
                    "from_station": seg.from_station,
                    "to_station": seg.to_station,
                    "station_count": len(seg.stations),
                    "distance_m": seg.distance_m,
                }
                for seg in path.segments()
            ],
        },
        "distance": {
            "meters": round(path.total_distance_m, 2),
            "kilometers": round(path.total_distance_m / 1000.0, 3),
        },
        "fare_yuan": path.fare,
        "estimated_time_minutes": path.estimated_time_minutes,
        "transfer_count": path.transfer_count,
        "transfers": [
            {
                "station": t.station_name,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in path.transfers
        ],
        "involved_lines": list(path.involved_lines),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


@dataclass
class Report:
    """A formatted query result that can be saved to a file.

    Attributes:
        format: 'text' or 'json'.
        content: The formatted content.
        output_file_path: Destination file; results are appended.
    """

    format: str
    content: str
    output_file_path: str

    def save(self):
        """Append the report to the output file and return its path.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(self.output_file_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.output_file_path, "a", encoding="utf-8") as fh:
            fh.write(self.content.rstrip("\n") + "\n")
            if self.format == FORMAT_JSON:
                # JSON Lines style: one document per line is not enforced, but
                # documents are separated by a newline.
                fh.write("\n")
            else:
                fh.write("-" * SEPARATOR_WIDTH + "\n")
        return self.output_file_path
