"""Report generation for route results (console text and JSON)."""

import json
from dataclasses import dataclass

from route_service import RouteResult

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: 'text' or 'json'.
        content: Rendered content.
    """

    format: str
    content: str


def format_distance(distance_m):
    """Format a distance in meters and kilometers.

    Short distances are primarily shown in meters, long ones in kilometers.
    """
    if distance_m < 1000:
        return f"{distance_m:.0f} m ({distance_m / 1000.0:.2f} km)"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def render_text(result):
    """Render a route result as console-friendly text."""
    summary = result.to_summary()
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("=" * 60)
    out.append(f"Query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Line preference: {', '.join(result.preferred_lines)}")
    out.append("-" * 60)
    out.append(f"Stations ({len(result.stations)}): " + " -> ".join(result.stations))
    out.append("Route details:")
    for index, segment in enumerate(result.segments, 1):
        stops = len(segment.stations) - 1
        out.append(
            f"  {index}. [{segment.line}] {segment.stations[0]} -> {segment.stations[-1]} "
            f"({stops} stops, {format_distance(segment.distance_m)})"
        )
        out.append("     " + " -> ".join(segment.stations))
    if result.transfers:
        out.append("Transfers:")
        for transfer in result.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("Transfers: none")
    out.append("Lines involved: " + ", ".join(result.lines))
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(result.total_distance_m)}")
    out.append(f"Transfer count: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.0f} min")
    out.append(f"Fare: {result.fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def route_to_dict(result):
    """Convert a route result to a JSON-serialisable dict."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.stations),
        "distance": {
            "meters": round(result.total_distance_m, 2),
            "kilometers": round(result.total_distance_m / 1000.0, 3),
        },
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": round(result.estimated_time_minutes, 2),
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start": s.stations[0],
                "end": s.stations[-1],
                "stations": list(s.stations),
                "distance_m": round(s.distance_m, 2),
            }
            for s in result.segments
        ],
    }


def render_json(result):
    """Render a route result as indented JSON."""
    return json.dumps(route_to_dict(result), ensure_ascii=False, indent=2)


def build_report(result, fmt):
    """Build a Report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if not isinstance(result, RouteResult):
        raise TypeError("build_report expects a RouteResult")
    if fmt == FORMAT_TEXT:
        return Report(format=FORMAT_TEXT, content=render_text(result))
    if fmt == FORMAT_JSON:
        return Report(format=FORMAT_JSON, content=render_json(result))
    raise ValueError(f"Unsupported format '{fmt}'")
