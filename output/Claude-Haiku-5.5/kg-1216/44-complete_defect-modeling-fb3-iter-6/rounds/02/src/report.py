"""Path visualization and export: console text and structured JSON reports."""

from __future__ import annotations

import json
from dataclasses import dataclass

from route_planner import Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class Report:
    """A rendered query result.

    Attributes:
        format: 'text' or 'json'.
        output_file: optional default file path for export.
        content: the rendered report body.
    """

    format: str
    output_file: str | None
    content: str

    def write(self, path: str | None = None) -> None:
        """Append the rendered content to a file (creates the file when needed)."""
        target = path or self.output_file
        if not target:
            raise ValueError("no output file specified")
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(self.content.rstrip("\n") + "\n\n")


def format_distance(meters: float) -> str:
    """Show short distances in meters and long distances in kilometers (both forms)."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def to_dict(route: Route) -> dict:
    """Structured representation of a route for JSON export."""
    return {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": route.mode,
            "max_transfers": route.max_transfers,
            "line_preference": route.preferred_lines,
        },
        "path": list(route.stations),
        "segments": [
            {
                "line": seg.line,
                "from": seg.start,
                "to": seg.end,
                "stop_count": seg.stop_count,
            }
            for seg in route.segments
        ],
        "distance_meters": round(route.total_distance_m, 2),
        "distance_km": round(route.total_distance_km, 3),
        "fare": route.fare,
        "estimated_time_minutes": route.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "involved_lines": list(route.involved_lines),
    }


def render_text(route: Route) -> str:
    """Console-formatted report with path details, segments, transfers and fare."""
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f"Route: {route.start} -> {route.end}")
    lines.append(f"Mode: {route.mode}")
    lines.append("-" * 60)
    lines.append(f"Station sequence ({len(route.stations)} stations):")
    for index, name in enumerate(route.stations, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments:")
    for seg in route.segments:
        lines.append(f"  [{seg.line}] {seg.start} -> {seg.end} ({seg.stop_count} stops)")
    lines.append("")
    if route.transfers:
        lines.append(f"Transfer stations ({len(route.transfers)}):")
        for t in route.transfers:
            lines.append(f"  - {t.station}: {t.from_line} -> {t.to_line}")
    else:
        lines.append("Transfer stations: none")
    lines.append(f"Involved lines: {', '.join(route.involved_lines)}")
    lines.append("-" * 60)
    lines.append(f"Total distance: {format_distance(route.total_distance_m)}")
    lines.append(f"Transfers: {route.transfer_count}")
    lines.append(f"Estimated time: {route.estimated_time_minutes:.1f} minutes")
    lines.append(f"Fare: {route.fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_json(route: Route) -> str:
    """JSON report for programmatic integration."""
    return json.dumps(to_dict(route), ensure_ascii=False, indent=2)


def build_report(route: Route, fmt: str = "text", output_file: str | None = None) -> Report:
    """Render a route in the requested format and wrap it in a Report."""
    if fmt == "text":
        content = render_text(route)
    elif fmt == "json":
        content = render_json(route)
    else:
        raise ValueError(f"unsupported output format '{fmt}'; use one of {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, output_file=output_file, content=content)
