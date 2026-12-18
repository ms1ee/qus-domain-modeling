"""Path summary generation and report rendering (console text and JSON)."""
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from fare_calculator import Sum_money
from models import Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report and where it should be written (if anywhere)."""

    format: str
    content: str
    output_file: Optional[str]


def summarize_route(route: Route) -> PathSummary:
    """Build a summary (distance in km, fare, transfers, time) for a route."""
    fare = Sum_money(route.total_distance_meters)
    return PathSummary(
        total_distance_km=route.total_distance_meters / 1000.0,
        total_fare_yuan=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def make_query_info(start: str, end: str, mode: str, max_transfers: Optional[int],
                    line_preference: Optional[str], timestamp: Optional[datetime] = None) -> Dict[str, Any]:
    """Bundle the query parameters used in reports."""
    when = timestamp or datetime.now()
    return {
        "start_station": start,
        "end_station": end,
        "mode": mode,
        "max_transfers": max_transfers,
        "line_preference": line_preference,
        "timestamp": when.isoformat(timespec="seconds"),
    }


def format_distance(meters: float) -> str:
    """Show short distances in meters and long distances in kilometers (both units given)."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(route: Route, summary: PathSummary, query: Dict[str, Any]) -> str:
    """Render a human-readable console report."""
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start_station']} -> {query['end_station']}")
    out.append(f"Mode: {query['mode']}")
    if query.get("max_transfers") is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query.get("line_preference"):
        out.append(f"Preferred line: {query['line_preference']}")
    out.append(f"Queried at: {query['timestamp']}")
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(route.total_distance_meters)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.0f} minutes")
    out.append(f"Lines involved: {', '.join(route.lines_involved) if route.lines_involved else 'none'}")
    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for idx, name in enumerate(route.station_sequence, start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append("-" * 60)
    out.append("Line segments:")
    if not route.segments:
        out.append("  (no travel required)")
    for seg in route.segments:
        out.append(f"  [{seg.line_name}] {' -> '.join(seg.station_names)} "
                   f"({format_distance(seg.distance_meters)})")
    out.append("Transfer stations:")
    if not route.transfer_points:
        out.append("  none")
    for tp in route.transfer_points:
        out.append(f"  {tp.station_name} (lines: {', '.join(tp.lines_involved)})")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(route: Route, summary: PathSummary, query: Dict[str, Any]) -> str:
    """Render a structured JSON report for programmatic use."""
    payload = {
        "query": query,
        "path": route.station_sequence,
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(route.total_distance_meters / 1000.0, 3),
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
        "transfer_count": route.transfer_count,
        "lines": route.lines_involved,
        "transfers": [
            {"station": tp.station_name, "lines": tp.lines_involved}
            for tp in route.transfer_points
        ],
        "segments": [
            {
                "line": seg.line_name,
                "stations": seg.station_names,
                "distance_meters": round(seg.distance_meters, 2),
            }
            for seg in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(route: Route, summary: PathSummary, query: Dict[str, Any],
                 fmt: str = "text", output_file: Optional[str] = None) -> Report:
    """Render a report in the requested format."""
    if fmt == "text":
        content = render_text(route, summary, query)
    elif fmt == "json":
        content = render_json(route, summary, query)
    else:
        raise ValueError(f"unsupported format '{fmt}', expected one of {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, content=content, output_file=output_file)


def write_report(report: Report) -> None:
    """Append the report content to its output file (no-op if no file is set)."""
    if not report.output_file:
        return
    with open(report.output_file, "a", encoding="utf-8") as fh:
        fh.write(report.content)
        fh.write("\n\n")
