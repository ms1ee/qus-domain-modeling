"""Path visualization, summary generation and report export.

Produces:
    * ``Path`` objects (line segments and transfers) from station names and edges
    * ``PathSummary`` (distance in km, fare, transfers, estimated time)
    * Console text reports and JSON reports wrapped in ``Report`` objects
"""

import json
from dataclasses import dataclass

from fare_calculator import Sum_money, calculate_estimated_time
from models import LineSegment, Path, Transfer

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a path."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: ``"text"`` or ``"json"``.
        content: The rendered report string.
    """

    format: str
    content: str


def build_path(station_names, edges, mode) -> Path:
    """Build a ``Path`` with line segments and transfers from a route.

    Args:
        station_names: Ordered station names (length = len(edges) + 1).
        edges: Ordered ``Edge`` objects of the route.
        mode: Query mode used.
    """
    segments = []
    transfers = []
    if edges:
        current_line = edges[0].line
        segment_stations = [station_names[0]]
        segment_distance = 0.0
        for i, edge in enumerate(edges):
            if edge.line != current_line:
                segments.append(LineSegment(current_line, segment_stations, segment_distance))
                transfers.append(
                    Transfer(len(transfers) + 1, station_names[i], current_line, edge.line)
                )
                current_line = edge.line
                segment_stations = [station_names[i]]
                segment_distance = 0.0
            segment_stations.append(station_names[i + 1])
            segment_distance += edge.distance
        segments.append(LineSegment(current_line, segment_stations, segment_distance))
    return Path(
        station_names=list(station_names),
        edges=list(edges),
        segments=segments,
        transfers=transfers,
        mode=mode,
    )


def build_summary(path: Path) -> PathSummary:
    """Extract total distance (km), total fare, transfers and estimated time from a path."""
    distance_m = path.total_distance_m
    return PathSummary(
        total_distance_km=distance_m / 1000.0,
        total_fare=Sum_money(distance_m),
        transfer_count=path.transfer_count,
        estimated_time_minutes=calculate_estimated_time(distance_m, path.transfer_count),
    )


def format_distance(distance_m: float) -> str:
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def format_text_report(query, path: Path, summary: PathSummary, fare) -> str:
    """Render the console text report."""
    rule = "=" * 60
    out = [
        rule,
        "Beijing Subway Fare Query",
        rule,
        f"From: {query.start_station}",
        f"To:   {query.end_station}",
        f"Mode: {query.mode}",
    ]
    if query.max_transfers is not None:
        out.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        out.append(f"Line preference: {query.line_preference}")
    out.append("")

    out.append(f"Route ({len(path.station_names)} stations):")
    for index, name in enumerate(path.station_names, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(path.segments, start=1):
        stops = len(segment.stations) - 1
        out.append(
            f"  [{index}] {segment.line}: {segment.stations[0]} -> {segment.stations[-1]} "
            f"({stops} stops, {format_distance(segment.distance_m)})"
        )
    out.append("")

    if path.transfers:
        out.append("Transfer stations:")
        for transfer in path.transfers:
            out.append(
                f"  {transfer.sequence_number}. {transfer.station}: "
                f"{transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(path.lines)}")
    out.append("")

    out.append(f"Total distance: {format_distance(path.total_distance_m)}")
    out.append(f"Total distance (km): {summary.total_distance_km:.2f}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {fare.fare_yuan} yuan")
    out.append(rule)
    return "\n".join(out)


def to_json_dict(query, path: Path, summary: PathSummary, fare) -> dict:
    """Return the structured (JSON-serializable) representation of a query result."""
    distance_m = path.total_distance_m
    return {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": {
            "stations": list(path.station_names),
            "segments": [
                {
                    "line": seg.line,
                    "stations": list(seg.stations),
                    "distance_m": round(seg.distance_m, 1),
                }
                for seg in path.segments
            ],
            "transfers": [
                {
                    "sequence_number": t.sequence_number,
                    "station": t.station,
                    "from_line": t.from_line,
                    "to_line": t.to_line,
                }
                for t in path.transfers
            ],
        },
        "distance": {
            "meters": round(distance_m, 1),
            "kilometers": round(distance_m / 1000.0, 3),
        },
        "fare": {
            "yuan": fare.fare_yuan,
            "calculated_distance_km": fare.calculated_distance_km,
        },
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": path.lines,
    }


def build_report(output_format, query, path: Path, summary: PathSummary, fare) -> Report:
    """Render a report in the requested format (``text`` or ``json``).

    Raises:
        ValueError: If the format is not supported.
    """
    if output_format == "text":
        return Report("text", format_text_report(query, path, summary, fare))
    if output_format == "json":
        content = json.dumps(
            to_json_dict(query, path, summary, fare), ensure_ascii=False, indent=2
        )
        return Report("json", content)
    raise ValueError(f"Unsupported output format '{output_format}'")
