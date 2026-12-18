"""Path summary generation and report formatting (console text, JSON, file output)."""

import json
from dataclasses import dataclass


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_meters: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


def build_path_summary(route):
    """Extract a PathSummary from a RouteResult."""
    return PathSummary(
        total_distance_meters=route.total_distance_meters,
        total_fare=route.fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (plus meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _constraint_text(value):
    return "unlimited" if value is None else str(value)


def format_text_report(route):
    """Return a console-formatted report with path details and fare information."""
    summary = build_path_summary(route)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Query time      : {route.timestamp:%Y-%m-%d %H:%M:%S}")
    out.append(f"From            : {route.start_station}")
    out.append(f"To              : {route.end_station}")
    out.append(f"Mode            : {route.mode}")
    out.append(f"Max transfers   : {_constraint_text(route.max_transfers)}")
    out.append(f"Line preference : {route.line_preference or 'none'}")
    out.append("")
    out.append("Station sequence (end to start):")
    for index, name in enumerate(reversed(route.stations), start=1):
        out.append(f"  {index:>2}. {name}")
    out.append("")
    out.append("Route segments:")
    for seg in route.segments:
        out.append(
            f"  [{seg.line}] {seg.start} -> {seg.end} "
            f"({seg.station_count} stations, {format_distance(seg.distance_meters)})")
    out.append("Transfer stations:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  None")
    out.append("")
    out.append(f"Lines involved  : {', '.join(route.lines)}")
    out.append(f"Total distance  : {format_distance(summary.total_distance_meters)}")
    out.append(f"Transfers       : {summary.transfer_count}")
    out.append(f"Estimated time  : {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.total_fare} yuan")
    return "\n".join(out)


def build_json_payload(route):
    """Return a JSON-serializable dict describing the route."""
    summary = build_path_summary(route)
    return {
        "query": {
            "start_station": route.start_station,
            "end_station": route.end_station,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.line_preference,
            "timestamp": route.timestamp.isoformat(),
        },
        "path": {
            "stations": list(route.stations),
            "station_count": len(route.stations),
            "segments": [
                {
                    "line": seg.line,
                    "start": seg.start,
                    "end": seg.end,
                    "station_count": seg.station_count,
                    "distance_meters": round(seg.distance_meters, 2),
                }
                for seg in route.segments
            ],
        },
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "distance_meters": round(summary.total_distance_meters, 2),
        "distance_km": round(summary.total_distance_meters / 1000.0, 3),
        "fare_yuan": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": list(route.lines),
    }


def format_json_report(route):
    """Return the route report as a formatted JSON string."""
    return json.dumps(build_json_payload(route), ensure_ascii=False, indent=2)


def write_report(content, output_file):
    """Write report content to a file (UTF-8, overwriting existing content).

    Returns:
        str: The path written to.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
    return output_file
