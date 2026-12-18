"""Path summary, visualization and report export (text and JSON)."""

import json
from dataclasses import dataclass
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Query, Route, RouteSegment

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


@dataclass
class Report:
    """A rendered report and where it was written (if anywhere)."""

    format: str
    content: str
    output_file: Optional[str] = None


def build_summary(route: Route) -> PathSummary:
    """Extract distance, fare, transfer count and estimated time from a route."""
    distance = route.total_distance_meters
    transfers = route.transfer_count
    return PathSummary(
        total_distance_meters=distance,
        total_fare_yuan=Sum_money(distance),
        transfer_count=transfers,
        estimated_time_minutes=calculate_estimated_time(distance, transfers),
    )


def format_distance(meters: float) -> str:
    """Meters for short distances, kilometers (with meters) for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def group_segments(segments: List[RouteSegment]) -> List[Dict]:
    """Merge consecutive segments that share a line into line runs."""
    groups: List[Dict] = []
    for segment in segments:
        if groups and groups[-1]["line"] == segment.line:
            groups[-1]["stations"].append(segment.end_station)
            groups[-1]["distance"] += segment.distance_meters
        else:
            groups.append(
                {
                    "line": segment.line,
                    "stations": [segment.start_station, segment.end_station],
                    "distance": segment.distance_meters,
                }
            )
    return groups


def _query_mode_label(query: Query) -> str:
    return MODE_LABELS.get(query.mode, query.mode)


def render_text(query: Query, route: Route, summary: PathSummary, notes: Optional[List[str]] = None) -> str:
    """Console-formatted report with path details and fare information."""
    lines: List[str] = []
    lines.append("=" * 50)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * 50)
    lines.append(f"From: {query.start_station}")
    lines.append(f"To:   {query.end_station}")
    lines.append(f"Mode: {_query_mode_label(query)}")
    if query.max_transfers is not None:
        lines.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        lines.append(f"Line preference: {query.line_preference}")

    if notes:
        lines.append("")
        lines.append("Notes:")
        for note in notes:
            lines.append(f"  - {note}")

    lines.append("")
    lines.append("Station sequence (from end to start):")
    for index, station in enumerate(reversed(route.station_sequence), start=1):
        lines.append(f"  {index:>3}. {station}")

    lines.append("")
    lines.append("Line segments:")
    for group in group_segments(route.segments):
        walk = " -> ".join(group["stations"])
        lines.append(f"  [{group['line']}] {walk} ({format_distance(group['distance'])})")

    lines.append("")
    lines.append(f"Transfers ({route.transfer_count}):")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(f"  * {transfer.station}: {', '.join(transfer.line_names)}")
    else:
        lines.append("  None")

    lines.append("")
    lines.append("Summary:")
    lines.append(f"  Total distance: {format_distance(summary.total_distance_meters)}")
    lines.append(f"  Transfers: {summary.transfer_count}")
    lines.append(f"  Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    lines.append(f"  Lines involved: {', '.join(route.lines)}")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append("")
    return "\n".join(lines)


def render_json(query: Query, route: Route, summary: PathSummary, notes: Optional[List[str]] = None) -> str:
    """Structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_sequence),
        "segments": [
            {
                "start_station": segment.start_station,
                "end_station": segment.end_station,
                "distance_meters": segment.distance_meters,
                "line": segment.line,
            }
            for segment in route.segments
        ],
        "distance_meters": summary.total_distance_meters,
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "transfers": [
            {"station": transfer.station, "lines": list(transfer.line_names)}
            for transfer in route.transfers
        ],
        "lines": route.lines,
        "notes": list(notes or []),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_report(content: str, output_file: str, append: bool = False) -> Report:
    """Write rendered report content to a file."""
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return Report(format="file", content=content, output_file=output_file)
