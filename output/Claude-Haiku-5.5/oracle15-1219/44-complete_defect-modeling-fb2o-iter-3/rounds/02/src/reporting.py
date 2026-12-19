"""Path visualization, summary and report export.

Supports console text output and structured JSON output, and can write
reports to a file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import List, Optional

from fare_calculator import Fare
from models import Query, Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class Report:
    """A generated report."""

    format: str
    content: str
    output_file: Optional[str] = None


@dataclass(frozen=True)
class PathSummary:
    """Key information extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


class ReportGenerator:
    """Generates path reports in the supported formats."""

    def __init__(self) -> None:
        self.supported_formats: List[str] = list(SUPPORTED_FORMATS)

    def summarize(self, route: Route, fare: Fare) -> PathSummary:
        """Extract the key summary figures from a route and its fare."""
        return PathSummary(
            total_distance_km=route.total_distance_meters / 1000.0,
            total_fare_yuan=fare.amount_yuan,
            transfer_count=route.transfer_count,
            estimated_time_minutes=route.estimated_time_minutes,
        )

    def generate(self, route: Route, query: Query, fare: Fare,
                 fmt: str = "text", output_file: Optional[str] = None) -> Report:
        """Generate a report in the requested format.

        Raises:
            ValueError: if the format is not supported.
        """
        fmt = (fmt or "text").lower()
        if fmt not in self.supported_formats:
            raise ValueError(f"unsupported format {fmt!r}, choose from {', '.join(self.supported_formats)}")
        if fmt == "json":
            content = self._format_json(route, query, fare)
        else:
            content = self._format_text(route, query, fare)
        return Report(format=fmt, content=content, output_file=output_file)

    def _format_text(self, route: Route, query: Query, fare: Fare) -> str:
        """Build the console-formatted text report."""
        summary = self.summarize(route, fare)
        max_t = "unlimited" if query.max_transfers is None else str(query.max_transfers)
        pref = ", ".join(query.line_preference) or "none"
        out: List[str] = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query")
        out.append("=" * 60)
        out.append(f"Start: {query.start_station}")
        out.append(f"End: {query.end_station}")
        out.append(f"Mode: {query.mode}")
        out.append(f"Max transfers: {max_t}")
        out.append(f"Line preference: {pref}")
        out.append("")

        out.append(f"Station sequence ({len(route.station_sequence)} stations):")
        for index, name in enumerate(route.station_sequence, start=1):
            out.append(f"  {index:>3}. {name}")
        out.append("")

        out.append("Line segments:")
        if route.segments:
            for seg in route.segments:
                out.append(f"  [{seg.line}] {seg.from_station} -> {seg.to_station} "
                           f"({format_distance(seg.distance_meters)})")
        else:
            out.append("  (no travel required)")
        out.append("")

        out.append("Transfers:")
        if route.transfers:
            for transfer in route.transfers:
                out.append(f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}")
        else:
            out.append("  none")
        out.append(f"Involved lines: {', '.join(route.lines) or 'none'}")
        out.append("")

        out.append("Summary:")
        out.append(f"  Total distance: {format_distance(route.total_distance_meters)}")
        out.append(f"  Transfer count: {summary.transfer_count}")
        out.append(f"  Estimated time: {summary.estimated_time_minutes:.1f} minutes")
        out.append(f"Fare: {summary.total_fare_yuan} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    def _format_json(self, route: Route, query: Query, fare: Fare) -> str:
        """Build the structured JSON report."""
        payload = {
            "query": {
                "start_station": query.start_station,
                "end_station": query.end_station,
                "mode": query.mode,
                "max_transfers": query.max_transfers,
                "line_preference": list(query.line_preference),
            },
            "path": list(route.station_sequence),
            "distance": {
                "meters": round(route.total_distance_meters, 2),
                "kilometers": round(route.total_distance_meters / 1000.0, 3),
            },
            "fare": {
                "amount_yuan": fare.amount_yuan,
                "chargeable_distance_km": fare.chargeable_distance_km,
            },
            "estimated_time_minutes": round(route.estimated_time_minutes, 2),
            "transfer_count": route.transfer_count,
            "involved_lines": list(route.lines),
            "segments": [
                {
                    "from_station": seg.from_station,
                    "to_station": seg.to_station,
                    "line": seg.line,
                    "distance_meters": round(seg.distance_meters, 2),
                }
                for seg in route.segments
            ],
            "transfers": [
                {
                    "station": t.station_name,
                    "from_line": t.from_line,
                    "to_line": t.to_line,
                }
                for t in route.transfers
            ],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)


def write_report(report: Report, path: str, append: bool = True) -> None:
    """Write a report to a file (UTF-8).

    Args:
        report: the report to write.
        path: destination file path; parent directories are created if needed.
        append: append to the file if True, otherwise overwrite it.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
    report.output_file = path
