"""Path visualization, summary generation and report export.

Reports are available as console text or as structured JSON, and can be
written to a file.
"""

import json
from dataclasses import dataclass

from fare_calculator import calculate_estimated_time  # noqa: F401  (time model used by RouteResult)

REPORT_FORMATS = ("text", "json")

MODE_DESCRIPTIONS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


@dataclass
class PathSummary:
    """Key information extracted from a planned path."""

    total_distance_meters: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def build_summary(route):
    """Extract a ``PathSummary`` from a ``RouteResult``."""
    return PathSummary(
        total_distance_meters=route.distance_meters,
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


class ReportGenerator:
    """Generates path reports in text or JSON format and saves them to a file."""

    def __init__(self, output_format="text", output_file=None):
        if output_format not in REPORT_FORMATS:
            raise ValueError(f"unsupported format {output_format!r}; expected 'text' or 'json'")
        self.output_format = output_format
        self.output_file = output_file

    def generate(self, route):
        """Generate the report in the configured format."""
        if self.output_format == "json":
            return self.to_json(route)
        return self.to_text(route)

    def to_text(self, route):
        """Render the console-formatted report."""
        summary = build_summary(route)
        mode_text = MODE_DESCRIPTIONS.get(route.mode, route.mode)
        max_text = "no limit" if route.max_transfers is None else str(route.max_transfers)
        pref_text = ", ".join(route.preferred_lines) if route.preferred_lines else "none"

        out = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query")
        out.append("=" * 60)
        out.append(f"Query          : {route.start} -> {route.end}")
        out.append(f"Mode           : {mode_text}")
        out.append(f"Max transfers  : {max_text}")
        out.append(f"Line preference: {pref_text}")
        out.append("")

        out.append(f"Station sequence (end -> start, {len(route.path)} stations):")
        for index, name in enumerate(reversed(route.path), start=1):
            out.append(f"  {index:>3}. {name}")
        out.append("")

        out.append("Line segments (start -> end):")
        if not route.segments:
            out.append("  (none)")
        for index, segment in enumerate(route.segments, start=1):
            out.append(
                f"  {index}. [{segment['line']}] {segment['start']} -> {segment['end']} "
                f"({len(segment['stations']) - 1} stops, {format_distance(segment['distance_meters'])})"
            )
        out.append("")

        out.append("Transfers:")
        if not route.transfers:
            out.append("  (none)")
        for transfer in route.transfers:
            lines = ", ".join(transfer["lines"]) if transfer["lines"] else "-"
            out.append(
                f"  - at {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']} "
                f"(lines at station: {lines})"
            )
        out.append("")

        out.append("Path summary:")
        out.append(f"  Total distance : {format_distance(summary.total_distance_meters)}")
        out.append(f"  Transfers      : {summary.transfer_count}")
        out.append(f"  Estimated time : {summary.estimated_time_minutes:.1f} min")
        out.append(f"  Lines involved : {', '.join(route.lines) if route.lines else '-'}")
        out.append("")
        out.append(f"Fare: {summary.total_fare} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    def to_json_dict(self, route):
        """Build the structured representation of a route."""
        max_transfers = route.max_transfers
        return {
            "query": {
                "start": route.start,
                "end": route.end,
                "mode": route.mode,
                "max_transfers": max_transfers,
                "line_preference": list(route.preferred_lines),
            },
            "path": list(route.path),
            "path_order": "start_to_end",
            "distance_meters": round(route.distance_meters, 2),
            "distance_km": round(route.distance_meters / 1000.0, 3),
            "fare": route.fare,
            "fare_unit": "yuan",
            "estimated_time_minutes": round(route.estimated_time_minutes, 2),
            "transfer_count": route.transfer_count,
            "lines": list(route.lines),
            "transfers": [
                {
                    "station": t["station"],
                    "from_line": t["from_line"],
                    "to_line": t["to_line"],
                }
                for t in route.transfers
            ],
            "segments": [
                {
                    "line": s["line"],
                    "start": s["start"],
                    "end": s["end"],
                    "stations": list(s["stations"]),
                    "distance_meters": round(s["distance_meters"], 2),
                }
                for s in route.segments
            ],
        }

    def to_json(self, route):
        """Render the JSON report as a string."""
        return json.dumps(self.to_json_dict(route), ensure_ascii=False, indent=2)

    def save(self, content):
        """Write report content to the configured output file.

        Returns:
            str: The path written to.

        Raises:
            ValueError: If no output file is configured.
            OSError: If the file cannot be written.
        """
        if not self.output_file:
            raise ValueError("no output file configured")
        with open(self.output_file, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
        return self.output_file
