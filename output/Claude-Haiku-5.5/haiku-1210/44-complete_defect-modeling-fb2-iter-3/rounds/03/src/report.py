"""Path visualization and report export (text, JSON, and file output)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

from route_service import RouteResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short trips, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


@dataclass
class PathSummary:
    """Key figures extracted from a route result."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float

    @classmethod
    def from_route(cls, route: RouteResult) -> "PathSummary":
        """Build a summary from a route result."""
        return cls(
            total_distance_km=round(route.total_distance_m / 1000.0, 3),
            total_fare_yuan=route.fare_yuan,
            transfer_count=route.transfer_count,
            estimated_time_minutes=route.estimated_time_min,
        )


def format_text(route: RouteResult) -> str:
    """Render a route as human-readable console text."""
    q = route.query
    max_t = q.max_transfers if q.max_transfers is not None else "unlimited"
    pref = q.line_preference if q.line_preference else "none"
    summary = PathSummary.from_route(route)
    out = [
        "=" * 60,
        "Beijing Subway Fare Query",
        "=" * 60,
        f"From: {q.start_station}",
        f"To: {q.end_station}",
        f"Mode: {q.mode}",
        f"Max transfers: {max_t}",
        f"Line preference: {pref}",
        "",
        f"Total distance: {format_distance(route.total_distance_m)}",
        f"Total distance (km): {summary.total_distance_km:.3f}",
        f"Transfers: {route.transfer_count}",
        f"Estimated time: {route.estimated_time_min:.1f} minutes",
        f"Lines involved: {', '.join(route.lines)}",
        "",
        "Route details:",
    ]
    for idx, seg in enumerate(route.segments, 1):
        out.append(f"  {idx}. [{seg.line}] {seg.from_station} -> {seg.to_station} "
                   f"({seg.hops} stops, {format_distance(seg.distance_m)})")
        if idx - 1 < len(route.transfers):
            t = route.transfers[idx - 1]
            out.append(f"     Transfer at {t.station}: {t.from_line} -> {t.to_line}")
    if not route.segments:
        out.append("  (no segments)")
    out.append("")
    out.append(f"Station sequence ({len(route.station_names)} stations):")
    out.append("  " + " -> ".join(route.station_names))
    out.append("")
    out.append(f"Fare: {route.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_dict(route: RouteResult) -> dict:
    """Convert a route result into a JSON-serializable dictionary."""
    q = route.query
    return {
        "query": {
            "start_station": q.start_station,
            "end_station": q.end_station,
            "mode": q.mode,
            "max_transfers": q.max_transfers,
            "line_preference": q.line_preference,
            "timestamp": q.timestamp,
        },
        "path": list(route.station_names),
        "distance": {
            "meters": round(route.total_distance_m, 2),
            "kilometers": round(route.total_distance_m / 1000.0, 3),
        },
        "fare": {"amount_yuan": route.fare_yuan},
        "estimated_time_minutes": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "lines": list(route.lines),
        "segments": [
            {
                "line": s.line,
                "from_station": s.from_station,
                "to_station": s.to_station,
                "stops": s.hops,
                "distance_meters": round(s.distance_m, 2),
            }
            for s in route.segments
        ],
    }


def format_json(route: RouteResult) -> str:
    """Render a route as an indented JSON document."""
    return json.dumps(to_dict(route), ensure_ascii=False, indent=2)


def build_report(route: RouteResult, fmt: str = FORMAT_TEXT) -> str:
    """Build a report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return format_text(route)
    if fmt == FORMAT_JSON:
        return format_json(route)
    raise ValueError(f"unsupported output format '{fmt}'")


def export_report(content: str, output_file: str, append: bool = True) -> None:
    """Write report content to a file, creating parent directories if needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
