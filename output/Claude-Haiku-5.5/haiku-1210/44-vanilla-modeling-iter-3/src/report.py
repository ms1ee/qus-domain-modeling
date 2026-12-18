"""Path visualization, summary generation and report export.

Produces console text and JSON reports containing the station sequence,
line segments, transfer details, distance, fare and estimated time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .fare_calculator import Sum_money, calculate_estimated_time
from .models import Path, PathSummary

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered path report.

    Attributes:
        format: "text" or "json".
        content: The rendered report content.
        generated_at: Time the report was generated.
    """

    format: str
    content: str
    generated_at: datetime


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers otherwise."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(path: Path) -> PathSummary:
    """Extract total distance, fare, transfers and estimated time from a path."""
    return PathSummary(
        total_distance_km=round(path.total_distance_meters / 1000.0, 3),
        total_fare_yuan=Sum_money(path.total_distance_meters),
        transfer_count=path.transfer_count,
        estimated_time_minutes=calculate_estimated_time(
            path.total_distance_meters, path.transfer_count
        ),
    )


def build_segments(path: Path) -> list[dict[str, Any]]:
    """Split the route into continuous single-line segments."""
    edges = path.edges
    if not edges:
        return []
    names = path.station_sequence
    segments: list[dict[str, Any]] = []
    start = 0
    for index in range(1, len(edges) + 1):
        if index == len(edges) or edges[index].line != edges[start].line:
            segment_edges = edges[start:index]
            segments.append(
                {
                    "line": segment_edges[0].line,
                    "start_station": names[start],
                    "end_station": names[index],
                    "station_count": index - start + 1,
                    "distance_meters": sum(edge.distance for edge in segment_edges),
                }
            )
            start = index
    return segments


def build_transfers(path: Path) -> list[dict[str, str]]:
    """Describe each transfer station with the lines before and after it."""
    transfers: list[dict[str, str]] = []
    edges = path.edges
    for index in range(1, len(edges)):
        if edges[index - 1].line != edges[index].line:
            transfers.append(
                {
                    "station": path.station_sequence[index],
                    "from_line": edges[index - 1].line,
                    "to_line": edges[index].line,
                }
            )
    return transfers


def _render_text(path: Path, query_info: dict[str, Any], summary: PathSummary,
                 segments: list[dict[str, Any]], transfers: list[dict[str, str]]) -> str:
    lines: list[str] = []
    lines.append("=" * 56)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * 56)
    lines.append(f"From: {query_info.get('start')}")
    lines.append(f"To: {query_info.get('end')}")
    lines.append(f"Mode: {query_info.get('mode')}")
    max_transfers = query_info.get("max_transfers")
    lines.append(f"Max transfers: {'unlimited' if max_transfers is None else max_transfers}")
    lines.append(f"Line preference: {query_info.get('line_preference') or 'none'}")
    lines.append("")
    lines.append("Station sequence:")
    for index, name in enumerate(path.station_sequence, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments:")
    if segments:
        for seg in segments:
            lines.append(
                f"  [{seg['line']}] {seg['start_station']} -> {seg['end_station']} "
                f"({seg['station_count']} stations, {format_distance(seg['distance_meters'])})"
            )
    else:
        lines.append("  (no travel required)")
    lines.append("")
    lines.append("Transfers:")
    if transfers:
        for transfer in transfers:
            lines.append(
                f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        lines.append("  None")
    lines.append("")
    lines.append(f"Involved lines: {', '.join(path.involved_lines) or 'None'}")
    lines.append(f"Total distance: {format_distance(path.total_distance_meters)}")
    lines.append(f"Total distance (km): {summary.total_distance_km:.2f}")
    lines.append(f"Number of transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append("=" * 56)
    return "\n".join(lines)


def _render_json(path: Path, query_info: dict[str, Any], summary: PathSummary,
                 segments: list[dict[str, Any]], transfers: list[dict[str, str]],
                 generated_at: datetime) -> str:
    payload = {
        "query": query_info,
        "path": path.station_sequence,
        "distance": {
            "meters": round(path.total_distance_meters, 2),
            "kilometers": summary.total_distance_km,
        },
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "transfer_details": transfers,
        "transfer_stations": path.transfer_stations,
        "involved_lines": path.involved_lines,
        "segments": segments,
        "generated_at": generated_at.isoformat(timespec="seconds"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(path: Path, query_info: dict[str, Any], fmt: str = FORMAT_TEXT) -> Report:
    """Render a path as a text or JSON report.

    Args:
        path: The computed route.
        query_info: Query details (start, end, mode, max_transfers, line_preference).
        fmt: "text" or "json".

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported output format '{fmt}'")
    summary = build_summary(path)
    segments = build_segments(path)
    transfers = build_transfers(path)
    generated_at = datetime.now()
    if fmt == FORMAT_JSON:
        content = _render_json(path, query_info, summary, segments, transfers, generated_at)
    else:
        content = _render_text(path, query_info, summary, segments, transfers)
    return Report(format=fmt, content=content, generated_at=generated_at)
