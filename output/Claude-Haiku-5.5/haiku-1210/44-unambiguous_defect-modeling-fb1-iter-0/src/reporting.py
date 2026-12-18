"""Report generation for computed paths: console text and structured JSON."""

from __future__ import annotations

import json

from models import Path, Query

SUPPORTED_FORMATS = ("text", "json")


def build_summary(path: Path) -> dict:
    """Extract key figures from a path: distance, fare, transfers and time."""
    return {
        "total_distance_m": round(path.total_distance, 1),
        "total_distance_km": round(path.total_distance_km, 2),
        "fare": path.fare,
        "transfer_count": path.transfer_count,
        "estimated_time_min": path.estimated_time,
        "station_count": len(path.station_sequence),
    }


class ReportGenerator:
    """Formats a Path and its Query as text or JSON.

    Attributes:
        format: Output format, either 'text' or 'json'.
    """

    def __init__(self, format: str = "text") -> None:
        normalized = format.lower()
        if normalized not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported output format '{format}'")
        self.format = normalized

    def generate(self, path: Path, query: Query) -> str:
        """Return the report in the configured format."""
        if self.format == "json":
            return self.generate_json(path, query)
        return self.generate_text(path, query)

    def generate_text(self, path: Path, query: Query) -> str:
        """Build a console-friendly report with stations, segments, transfers and fare."""
        transfer_names = {t.station for t in path.transfers}
        lines: list[str] = []
        lines.append("Beijing Subway Route Report")
        lines.append("=" * 40)
        lines.append(f"From: {query.start_station}")
        lines.append(f"To: {query.end_station}")
        lines.append(f"Mode: {query.mode}")
        if query.max_transfers is not None:
            lines.append(f"Max transfers: {query.max_transfers}")
        if query.line_preference:
            lines.append(f"Preferred line(s): {query.line_preference}")

        lines.append("")
        lines.append(f"Station sequence ({len(path.station_sequence)} stations):")
        for index, station in enumerate(path.station_sequence, start=1):
            marker = "  (transfer)" if station.name in transfer_names else ""
            lines.append(f"  {index:>3}. {station.name}{marker}")

        lines.append("")
        lines.append("Line segments:")
        for index, segment in enumerate(path.segments, start=1):
            stops = len(segment.stations) - 1
            lines.append(
                f"  {index}. [{segment.line}] {segment.start_station} -> {segment.end_station} "
                f"({stops} stop(s), {segment.distance / 1000.0:.2f} km)"
            )

        lines.append("")
        lines.append("Transfers:")
        if not path.transfers:
            lines.append("  None (direct ride)")
        else:
            for transfer in path.transfers:
                lines.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")

        lines.append("")
        lines.append(f"Lines involved: {', '.join(path.involved_lines)}")
        lines.append(
            f"Total distance: {path.total_distance:.0f} m ({path.total_distance_km:.2f} km)"
        )
        lines.append(f"Number of transfers: {path.transfer_count}")
        lines.append(f"Estimated travel time: {path.estimated_time:.1f} min")
        lines.append(f"Fare: {path.fare} yuan")
        return "\n".join(lines)

    def build_structure(self, path: Path, query: Query) -> dict:
        """Return the report as a JSON-serialisable dictionary."""
        return {
            "query": {
                "start": query.start_station,
                "end": query.end_station,
                "mode": query.mode,
                "max_transfers": query.max_transfers,
                "line_preference": query.line_preference,
            },
            "path": [station.name for station in path.station_sequence],
            "distance_m": round(path.total_distance, 1),
            "distance_km": round(path.total_distance_km, 2),
            "fare": path.fare,
            "estimated_time_min": path.estimated_time,
            "transfer_count": path.transfer_count,
            "involved_lines": path.involved_lines,
            "transfers": [
                {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
                for t in path.transfers
            ],
            "segments": [
                {
                    "line": seg.line,
                    "start": seg.start_station,
                    "end": seg.end_station,
                    "stations": list(seg.stations),
                    "distance_m": round(seg.distance, 1),
                }
                for seg in path.segments
            ],
            "summary": build_summary(path),
        }

    def generate_json(self, path: Path, query: Query) -> str:
        """Return the report as an indented JSON document."""
        return json.dumps(self.build_structure(path, query), ensure_ascii=False, indent=2)
