"""
Path summary generation and report formatting.

Produces console text reports and structured JSON reports, and can export
them to a file.
"""

import json
import os
from dataclasses import dataclass
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import Path


@dataclass
class PathSummary:
    """Key information extracted from a path.

    Attributes:
        total_distance_m: Total distance in meters.
        total_fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time: Estimated travel time in minutes.
    """

    total_distance_m: float
    total_fare: int
    transfer_count: int
    estimated_time: float


@dataclass
class Report:
    """A generated report.

    Attributes:
        format: "text" or "json".
        content: The rendered report content.
        output_file: File the report was exported to, if any.
    """

    format: str
    content: str
    output_file: Optional[str] = None


def summarize_path(path):
    """Compute the summary (distance, fare, transfers, time) of a path."""
    total = path.total_distance
    return PathSummary(
        total_distance_m=total,
        total_fare=Sum_money(total),
        transfer_count=path.transfer_count,
        estimated_time=calculate_estimated_time(total, path.transfer_count),
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


class ReportGenerator:
    """Generates reports in the supported formats."""

    SUPPORTED_FORMATS = ("text", "json")

    def __init__(self):
        self.supported_formats = list(self.SUPPORTED_FORMATS)

    def generate(self, path, query, fmt="text", summary=None):
        """Generate a report for a path.

        Args:
            path: The ``Path`` to report.
            query: Dict with keys start, end, mode, max_transfers, line_preference.
            fmt: "text" or "json".
            summary: Optional precomputed ``PathSummary``.

        Returns:
            Report: The generated report.

        Raises:
            ValueError: If the format is not supported.
        """
        fmt = (fmt or "text").lower()
        if fmt not in self.supported_formats:
            raise ValueError(f"Unsupported format '{fmt}'")
        summary = summary if summary is not None else summarize_path(path)
        if fmt == "json":
            content = self._json_content(path, query, summary)
        else:
            content = self._text_content(path, query, summary)
        return Report(format=fmt, content=content)

    def export(self, report, output_file, append=True):
        """Write a report to a file.

        Args:
            report: The ``Report`` to write.
            output_file: Destination path.
            append: Append to an existing file when True, overwrite otherwise.

        Returns:
            str: The path written to.
        """
        directory = os.path.dirname(os.path.abspath(output_file))
        os.makedirs(directory, exist_ok=True)
        mode = "a" if append else "w"
        with open(output_file, mode, encoding="utf-8") as handle:
            handle.write(report.content)
            handle.write("\n")
        report.output_file = output_file
        return output_file

    def _text_content(self, path, query, summary):
        """Render the console-formatted text report."""
        preferences = ", ".join(query.get("line_preference") or []) or "none"
        max_transfers = query.get("max_transfers")
        lines = [
            "=" * 60,
            "Beijing Subway Fare Query Result",
            "=" * 60,
            f"Start station   : {query.get('start')}",
            f"End station     : {query.get('end')}",
            f"Query mode      : {query.get('mode')}",
            f"Max transfers   : {max_transfers if max_transfers is not None else 'unlimited'}",
            f"Line preference : {preferences}",
            "",
            "Station sequence (listed from end to start):",
            "  " + " -> ".join(reversed(path.stations)),
            "",
            "Route segments:",
        ]
        for segment in path.segments:
            lines.append(f"  [{segment['line']}] " + " -> ".join(segment["stations"]))

        lines.append("")
        lines.append(f"Total distance  : {format_distance(summary.total_distance_m)}")
        lines.append(f"Transfers       : {summary.transfer_count}")
        if path.transfers:
            lines.append("Transfer details:")
            for transfer in path.transfers:
                all_lines = ", ".join(transfer["all_lines"])
                lines.append(
                    f"  - {transfer['station']} (interchange: {all_lines}): "
                    f"{transfer['from_line']} -> {transfer['to_line']}"
                )
        else:
            lines.append("Transfer details: none")
        lines.append(f"Lines involved  : {', '.join(path.involved_lines) or 'none'}")
        lines.append(f"Estimated time  : {summary.estimated_time:.1f} minutes")
        lines.append(f"Fare: {summary.total_fare} yuan")
        lines.append("=" * 60)
        return "\n".join(lines)

    def _json_content(self, path, query, summary):
        """Render the structured JSON report."""
        payload = {
            "query": {
                "start": query.get("start"),
                "end": query.get("end"),
                "mode": query.get("mode"),
                "max_transfers": query.get("max_transfers"),
                "line_preference": query.get("line_preference") or [],
            },
            "path": path.stations,
            "distance_m": round(summary.total_distance_m, 1),
            "distance_km": round(summary.total_distance_m / 1000.0, 3),
            "fare": summary.total_fare,
            "estimated_time_min": round(summary.estimated_time, 1),
            "transfer_count": summary.transfer_count,
            "lines": path.involved_lines,
            "transfers": path.transfers,
            "segments": path.segments,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
