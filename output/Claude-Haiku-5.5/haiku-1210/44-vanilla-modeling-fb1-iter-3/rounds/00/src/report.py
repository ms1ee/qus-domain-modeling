"""Path visualization and export in text and JSON formats."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, List, Optional

from models import Query, Route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class Report:
    """A rendered path report.

    Attributes:
        format: ``text`` or ``json``.
        content: The rendered report content.
        output_file: Path the report was last written to, if any.
    """

    format: str
    content: str
    output_file: Optional[str] = None

    def write(self, path: Optional[str] = None) -> str:
        """Write the report content to a file.

        Args:
            path: Destination path. Defaults to ``output_file``.

        Returns:
            The path the report was written to.

        Raises:
            ValueError: If no destination path is available.
            OSError: If the file cannot be written.
        """
        target = path or self.output_file
        if not target:
            raise ValueError("No output file specified")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(self.content)
            if not self.content.endswith("\n"):
                handle.write("\n")
        self.output_file = target
        return target


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_segments(route: Route) -> List[Dict[str, object]]:
    """Group consecutive edges on the same line into line segments."""
    segments: List[Dict[str, object]] = []
    edges = route.edges
    if not edges:
        return segments

    start_index = 0
    for index in range(1, len(edges) + 1):
        boundary = index == len(edges) or edges[index].line != edges[start_index].line
        if boundary:
            segments.append(
                {
                    "line": edges[start_index].line,
                    "from_station": route.stations[start_index],
                    "to_station": route.stations[index],
                    "stops": index - start_index,
                }
            )
            start_index = index
    return segments


def build_transfer_details(route: Route) -> List[Dict[str, str]]:
    """Return transfer details as dictionaries."""
    return [
        {
            "station": t.station,
            "from_line": t.from_line,
            "to_line": t.to_line,
        }
        for t in route.transfers
    ]


def build_summary(route: Route) -> Dict[str, object]:
    """Extract the key information of a route."""
    return {
        "total_distance_meters": round(route.total_distance_meters, 2),
        "total_distance_km": round(route.total_distance_meters / 1000.0, 3),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def render_text(route: Route, query: Query) -> str:
    """Render a console-formatted report."""
    bar = "=" * 60
    out: List[str] = [
        bar,
        "Beijing Subway Fare Report",
        bar,
        f"Query     : {query.start_station_name} -> {query.end_station_name}",
        f"Mode      : {query.mode}",
        f"Time      : {query.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "Summary",
        f"  Total distance : {format_distance(route.total_distance_meters)}",
        f"  Transfers      : {route.transfer_count}",
        f"  Estimated time : {route.estimated_time_minutes:.1f} min",
        f"  Lines involved : {', '.join(route.lines) if route.lines else 'none'}",
        f"Fare: {route.fare_yuan} yuan",
        "",
        "Line segments",
    ]

    segments = build_segments(route)
    if segments:
        for idx, seg in enumerate(segments, start=1):
            out.append(
                f"  {idx}. [{seg['line']}] {seg['from_station']} -> "
                f"{seg['to_station']} ({seg['stops']} stops)"
            )
    else:
        out.append("  (none)")

    out.append("")
    out.append("Transfer stations")
    if route.transfers:
        for t in route.transfers:
            out.append(f"  - {t.station}: {t.from_line} -> {t.to_line}")
    else:
        out.append("  (no transfers)")

    out.append("")
    out.append(f"Station sequence ({len(route.stations)} stations)")
    for idx, name in enumerate(route.stations, start=1):
        out.append(f"  {idx:>3}. {name}")
    out.append(bar)
    return "\n".join(out)


def render_json(route: Route, query: Query) -> str:
    """Render a structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "start_station": query.start_station_name,
            "end_station": query.end_station_name,
            "mode": query.mode,
            "timestamp": query.timestamp.isoformat(),
        },
        "path": list(route.stations),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": round(route.total_distance_meters / 1000.0, 3),
        "fare_yuan": route.fare_yuan,
        "fare": f"{route.fare_yuan} yuan",
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": build_transfer_details(route),
        "segments": build_segments(route),
        "summary": build_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(route: Route, query: Query, fmt: str = FORMAT_TEXT) -> Report:
    """Render a route report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return Report(format=fmt, content=render_text(route, query))
    if fmt == FORMAT_JSON:
        return Report(format=fmt, content=render_json(route, query))
    raise ValueError(f"Unsupported format '{fmt}', expected one of {SUPPORTED_FORMATS}")
