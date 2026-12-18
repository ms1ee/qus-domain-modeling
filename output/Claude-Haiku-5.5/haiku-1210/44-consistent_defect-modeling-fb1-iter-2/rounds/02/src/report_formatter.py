"""Path visualisation, summary generation and report export."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from fare_calculator import MINUTES_PER_TRANSFER, Sum_money, calculate_estimated_time
from models import Query, Route, Segment, SubwayError, Transfer

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_route(route: Route) -> PathSummary:
    """Compute distance, fare, transfer count and estimated time for a route."""
    fare = Sum_money(route.total_distance_meters)
    minutes = calculate_estimated_time(route.total_distance_meters, route.transfer_count)
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare_yuan=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=minutes,
    )


def build_segments(route: Route) -> List[Segment]:
    """Group consecutive edges served by the same line into segments."""
    segments: List[Segment] = []
    if not route.edges:
        return segments
    names = route.station_sequence
    start_index = 0
    current_line = route.edges[0].line
    distance = 0.0
    for index, edge in enumerate(route.edges):
        if edge.line != current_line:
            segments.append(Segment(names[start_index], names[index], current_line, distance))
            start_index = index
            current_line = edge.line
            distance = 0.0
        distance += edge.distance
    segments.append(Segment(names[start_index], names[-1], current_line, distance))
    return segments


def build_transfers(route: Route) -> List[Transfer]:
    """Identify interchange stations where the line changes."""
    transfers: List[Transfer] = []
    for index in range(1, len(route.edges)):
        previous_line = route.edges[index - 1].line
        next_line = route.edges[index].line
        if previous_line != next_line:
            transfers.append(
                Transfer(
                    station_name=route.station_sequence[index],
                    involved_lines=[previous_line, next_line],
                    transfer_time_minutes=MINUTES_PER_TRANSFER,
                )
            )
    return transfers


def format_distance(meters: float) -> str:
    """Use meters for short distances and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km"


def _distance_summary(meters: float) -> str:
    """Show both kilometers and meters for totals of 1 km or more."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def format_text(route: Route, query: Query, summary: PathSummary) -> str:
    """Render a human-readable console report."""
    lines: List[str] = []
    lines.append("=" * 50)
    lines.append("Beijing Subway Fare Report")
    lines.append("=" * 50)
    lines.append(f"From: {query.start_station}")
    lines.append(f"To:   {query.end_station}")
    lines.append(f"Mode: {query.mode}")
    lines.append("")
    lines.append("Station sequence (from end to start):")
    for index, name in enumerate(reversed(route.station_sequence), start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments (start -> end):")
    for segment in build_segments(route):
        lines.append(
            f"  [{segment.line_name}] {segment.start_station} -> {segment.end_station}"
            f" ({format_distance(segment.distance_meters)})"
        )
    lines.append("")
    transfers = build_transfers(route)
    lines.append("Transfers:")
    if not transfers:
        lines.append("  None")
    for transfer in transfers:
        lines.append(
            f"  - {transfer.station_name} (lines: {', '.join(transfer.involved_lines)})"
            f" ~{transfer.transfer_time_minutes:.0f} min"
        )
    lines.append("")
    lines.append(f"Total distance: {_distance_summary(summary.total_distance_meters)}")
    lines.append(f"Number of transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append("=" * 50)
    return "\n".join(lines)


def format_json(route: Route, query: Query, summary: PathSummary) -> str:
    """Render a structured JSON report for programmatic use."""
    payload: Dict[str, Any] = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "timestamp": query.timestamp.isoformat(),
        },
        "path": route.station_sequence,
        "distance_meters": round(summary.total_distance_meters, 2),
        "distance_km": round(summary.total_distance_meters / 1000.0, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": route.lines_used,
        "segments": [
            {
                "start_station": s.start_station,
                "end_station": s.end_station,
                "line": s.line_name,
                "distance_meters": round(s.distance_meters, 2),
            }
            for s in build_segments(route)
        ],
        "transfers": [
            {
                "station": t.station_name,
                "lines": t.involved_lines,
                "transfer_time_minutes": t.transfer_time_minutes,
            }
            for t in build_transfers(route)
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


class ReportFormatter:
    """Renders route reports in the configured format and optionally writes them to a file."""

    def __init__(self, format: str = "text", output_file: Optional[str] = None) -> None:
        if format not in SUPPORTED_FORMATS:
            raise ValueError(f"unsupported format '{format}', expected one of {SUPPORTED_FORMATS}")
        self.format = format
        self.output_file = output_file

    def render(self, route: Route, query: Query, summary: Optional[PathSummary] = None) -> str:
        """Return the report text for a route."""
        summary = summary or summarize_route(route)
        if self.format == "json":
            return format_json(route, query, summary)
        return format_text(route, query, summary)

    def write(self, route: Route, query: Query, summary: Optional[PathSummary] = None) -> str:
        """Render the report, write it to the output file if configured, and return it."""
        text = self.render(route, query, summary)
        if self.output_file:
            try:
                with open(self.output_file, "w", encoding="utf-8") as handle:
                    handle.write(text + "\n")
            except OSError as exc:
                raise SubwayError(f"cannot write output file '{self.output_file}': {exc}") from exc
        return text
