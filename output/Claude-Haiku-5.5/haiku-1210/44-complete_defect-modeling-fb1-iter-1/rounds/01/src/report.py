"""Path visualization and report export (console text, JSON, and files)."""

import dataclasses
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

try:
    from .route_service import QueryResult
except ImportError:
    from route_service import QueryResult


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: ``text`` or ``json``.
        content: Rendered report body.
        output_file: Path the report was exported to, if any.
    """

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(meters: float) -> str:
    """Format a distance showing meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text_report(result: QueryResult) -> str:
    """Render a console-friendly report with route segments, transfers and fare."""
    route = result.route
    config = result.config
    max_t = "unlimited" if config.max_transfers is None else str(config.max_transfers)
    preference = ", ".join(config.preferred_lines) if config.preferred_lines else "none"

    lines = [
        "=" * 60,
        "Beijing Subway Fare Query Result",
        "=" * 60,
        f"Starting station : {result.start_station}",
        f"Ending station   : {result.end_station}",
        f"Query mode       : {config.mode}",
        f"Max transfers    : {max_t}",
        f"Line preference  : {preference}",
        "",
        f"Station sequence ({len(route.station_sequence)} stations):",
        "  " + " -> ".join(route.station_sequence),
        "",
        "Route details:",
    ]
    for index, (line, stations) in enumerate(route.segments, start=1):
        lines.append(f"  [{index}] {line}: {' -> '.join(stations)}")

    if route.transfer_stations:
        for station, from_line, to_line in route.transfer_stations:
            lines.append(f"  Transfer at {station}: {from_line} -> {to_line}")
    else:
        lines.append("  No transfers (direct ride)")

    lines.extend([
        "",
        f"Total distance   : {format_distance(route.total_distance_meters)}",
        f"Transfers        : {route.transfer_count}",
        f"Involved lines   : {', '.join(route.involved_lines)}",
        f"Estimated time   : {route.estimated_time_minutes:.1f} minutes",
        f"Fare: {result.fare_yuan} yuan",
        "=" * 60,
    ])
    return "\n".join(lines)


def build_report_dict(result: QueryResult) -> Dict[str, Any]:
    """Build the structured (JSON-serializable) representation of a query result."""
    route = result.route
    config = result.config
    return {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": config.preferred_lines,
        },
        "path": list(route.station_sequence),
        "distance": {
            "meters": round(route.total_distance_meters, 2),
            "kilometers": round(route.total_distance_meters / 1000.0, 3),
        },
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": route.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "involved_lines": list(route.involved_lines),
        "transfers": [
            {"station": station, "from_line": from_line, "to_line": to_line}
            for station, from_line, to_line in route.transfer_stations
        ],
        "segments": [
            {"line": line, "stations": list(stations)} for line, stations in route.segments
        ],
        "summary": dataclasses.asdict(result.summary),
    }


def format_json_report(result: QueryResult) -> str:
    """Render the query result as a JSON document string."""
    return json.dumps(build_report_dict(result), ensure_ascii=False, indent=2)


def create_report(result: QueryResult, output_format: str = "text") -> Report:
    """Create a report in the requested format (``text`` or ``json``)."""
    if output_format == "json":
        return Report(format="json", content=format_json_report(result))
    if output_format == "text":
        return Report(format="text", content=format_text_report(result))
    raise ValueError(f"Unsupported output format: {output_format}")


def export_report(content: str, output_file: str) -> Report:
    """Write report content to a file (UTF-8), creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
    return Report(format="file", content=content, output_file=output_file)
