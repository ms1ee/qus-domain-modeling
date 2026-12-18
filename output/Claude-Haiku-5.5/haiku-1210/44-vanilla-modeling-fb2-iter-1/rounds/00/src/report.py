"""Path visualization, summary generation and report formatting."""

import json
from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER, MODE_SHORTEST_DISTANCE

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}

VALID_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route.

    Attributes:
        total_distance_km: Total distance in kilometers.
        total_fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_minutes: Estimated travel time in minutes.
    """

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_path(path):
    """Build a PathSummary (distance, fare, transfers, estimated time) for a Path."""
    distance_m = path.total_distance_meters
    transfers = path.transfer_count
    return PathSummary(
        total_distance_km=round(distance_m / 1000.0, 3),
        total_fare=Sum_money(distance_m),
        transfer_count=transfers,
        estimated_time_minutes=round(calculate_estimated_time(distance_m, transfers), 2),
    )


def format_distance(distance_m):
    """Show short distances in meters and long distances in kilometers (with meters)."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


class ReportFormatter:
    """Renders a query result as console text or JSON.

    Attributes:
        format: 'text' or 'json'.
    """

    def __init__(self, format="text"):
        if format not in VALID_FORMATS:
            raise ValueError(f"Unsupported format '{format}'")
        self.format = format

    def render(self, query, path, summary=None):
        """Render the report.

        Args:
            query: dict with keys start, end, mode, max_transfers, line_preference.
            path: The computed Path.
            summary: Optional PathSummary; computed from the path if omitted.

        Returns:
            str: The formatted report.
        """
        summary = summary or summarize_path(path)
        if self.format == "json":
            return self._render_json(query, path, summary)
        return self._render_text(query, path, summary)

    def _render_text(self, query, path, summary):
        """Console-friendly report with segments and transfer details."""
        out = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query Result")
        out.append("=" * 60)
        out.append(f"From: {query['start']}")
        out.append(f"To:   {query['end']}")
        out.append(f"Mode: {MODE_LABELS.get(query['mode'], query['mode'])}")
        if query.get("max_transfers") is not None:
            out.append(f"Max transfers: {query['max_transfers']}")
        if query.get("line_preference"):
            out.append(f"Line preference: {query['line_preference']}")
        out.append("")
        out.append(f"Station sequence ({len(path.station_sequence)} stations):")
        out.append("  " + " -> ".join(path.station_sequence))
        out.append("")
        out.append("Line segments:")
        segments = path.segments()
        previous_line = None
        for index, (line, names) in enumerate(segments, 1):
            if previous_line is not None:
                out.append(f"  >> Transfer at {names[0]} ({previous_line} -> {line})")
            out.append(f"  [{index}] {line} ({len(names) - 1} stops): " + " -> ".join(names))
            previous_line = line
        if not segments:
            out.append("  (no segments)")
        out.append("")
        transfer_stations = path.transfer_stations
        out.append("Transfer stations: " + (", ".join(transfer_stations) if transfer_stations else "none"))
        out.append("Lines involved: " + ", ".join(path.involved_lines))
        out.append("")
        out.append(f"Total distance: {format_distance(path.total_distance_meters)}")
        out.append(f"Number of transfers: {summary.transfer_count}")
        out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
        out.append(f"Fare: {summary.total_fare} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    def _render_json(self, query, path, summary):
        """Structured JSON report for programmatic integration."""
        payload = {
            "query": {
                "start": query["start"],
                "end": query["end"],
                "mode": query["mode"],
                "max_transfers": query.get("max_transfers"),
                "line_preference": query.get("line_preference"),
            },
            "path": {
                "stations": path.station_sequence,
                "station_count": len(path.station_sequence),
                "transfer_stations": path.transfer_stations,
                "segments": [
                    {"line": line, "stations": names} for line, names in path.segments()
                ],
            },
            "distance": {
                "meters": round(path.total_distance_meters, 1),
                "kilometers": summary.total_distance_km,
            },
            "fare": summary.total_fare,
            "estimated_time_minutes": summary.estimated_time_minutes,
            "transfer_count": summary.transfer_count,
            "involved_lines": path.involved_lines,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
