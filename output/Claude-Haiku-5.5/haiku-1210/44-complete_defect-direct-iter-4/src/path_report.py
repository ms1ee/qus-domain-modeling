"""Path visualization, summary generation, and report export."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from fare_calculator import FareCalculationError, Sum_money, calculate_estimated_time
from models import Edge
from network import SubwayNetwork
from pathfinding import MODE_COMPREHENSIVE, MODE_LEAST_TRANSFER, MODE_SHORTEST_DISTANCE

MODE_LABELS = {
    MODE_SHORTEST_DISTANCE: "Shortest distance",
    MODE_LEAST_TRANSFER: "Minimum transfers",
    MODE_COMPREHENSIVE: "Comprehensive optimal",
}


class ReportError(Exception):
    """Raised when a report cannot be built from the given route."""


@dataclass
class TransferInfo:
    """A transfer point: the station and the lines changed between."""

    station: str
    from_line: str
    to_line: str


@dataclass
class LineSegment:
    """A maximal run of consecutive stations on the same line."""

    line: str
    start_station: str
    end_station: str
    stops: int
    distance_m: int


@dataclass
class PathReport:
    """All information describing one computed route."""

    start: str
    end: str
    mode: str
    stations: list[str]
    segments: list[LineSegment]
    transfers: list[TransferInfo]
    lines: list[str]
    total_distance_m: int
    fare: int
    estimated_minutes: float
    _extra: dict = field(default_factory=dict)

    @property
    def transfer_count(self) -> int:
        """Number of transfers required."""
        return len(self.transfers)

    def summary(self) -> dict:
        """Key information: distance in km, fare, transfers, estimated time."""
        return {
            "total_distance_km": round(self.total_distance_m / 1000.0, 2),
            "fare": self.fare,
            "transfer_count": self.transfer_count,
            "estimated_time_minutes": self.estimated_minutes,
        }


def format_distance(distance_m: int) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m} m)"


def build_report(
    network: SubwayNetwork,
    nodes: list[int],
    edges: list[Edge],
    start: str,
    end: str,
    mode: str,
) -> PathReport:
    """Create a PathReport from a computed station sequence and its edges.

    Raises:
        ReportError: If the route is empty or fare/time calculation fails.
    """
    if not nodes or len(nodes) != len(edges) + 1:
        raise ReportError("invalid route data")

    stations = [network.number_to_station[number] for number in nodes]
    total = sum(edge.distance for edge in edges)

    transfers: list[TransferInfo] = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(TransferInfo(stations[i], edges[i - 1].line, edges[i].line))

    segments: list[LineSegment] = []
    for i, edge in enumerate(edges):
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.end_station = stations[i + 1]
            segment.stops += 1
            segment.distance_m += edge.distance
        else:
            segments.append(LineSegment(edge.line, stations[i], stations[i + 1], 1, edge.distance))

    lines: list[str] = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    try:
        fare = Sum_money(total)
        minutes = calculate_estimated_time(total, len(transfers))
    except FareCalculationError as exc:
        raise ReportError(str(exc)) from exc

    return PathReport(
        start=start,
        end=end,
        mode=mode,
        stations=stations,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_m=total,
        fare=fare,
        estimated_minutes=minutes,
    )


def format_text(report: PathReport) -> str:
    """Render the report as console-friendly text."""
    out: list[str] = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 60)
    out.append(f"Starting station : {report.start}")
    out.append(f"Ending station   : {report.end}")
    out.append(f"Query mode       : {MODE_LABELS.get(report.mode, report.mode)}")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(report.stations)} stations):")
    for index, name in enumerate(report.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for segment in report.segments:
        out.append(
            f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
            f"({segment.stops} stop(s), {format_distance(segment.distance_m)})"
        )
    out.append("")
    out.append("Transfers:")
    if report.transfers:
        for transfer in report.transfers:
            out.append(f"  {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("  None (direct ride)")
    out.append("")
    out.append(f"Lines involved   : {', '.join(report.lines)}")
    out.append(f"Total distance   : {format_distance(report.total_distance_m)}")
    out.append(f"Transfer count   : {report.transfer_count}")
    out.append(f"Estimated time   : {report.estimated_minutes:.1f} min")
    out.append(f"Fare: {report.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def to_dict(report: PathReport) -> dict:
    """Return a JSON-serializable structure describing the report."""
    return {
        "query": {"start": report.start, "end": report.end, "mode": report.mode},
        "path": list(report.stations),
        "distance": {
            "meters": report.total_distance_m,
            "kilometers": round(report.total_distance_m / 1000.0, 2),
        },
        "fare": report.fare,
        "estimated_time_minutes": report.estimated_minutes,
        "transfer_count": report.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in report.transfers
        ],
        "lines": list(report.lines),
        "segments": [
            {
                "line": s.line,
                "start": s.start_station,
                "end": s.end_station,
                "stops": s.stops,
                "distance_m": s.distance_m,
            }
            for s in report.segments
        ],
        "summary": report.summary(),
    }


def format_report(report: PathReport, fmt: str) -> str:
    """Render the report in the requested format ('text' or 'json')."""
    if fmt == "json":
        return json.dumps(to_dict(report), ensure_ascii=False, indent=2)
    if fmt == "text":
        return format_text(report)
    raise ValueError(f"unsupported output format '{fmt}'")


def write_report(text: str, output_file: str) -> None:
    """Append a rendered report to ``output_file``, creating directories as needed.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(text + "\n\n")
