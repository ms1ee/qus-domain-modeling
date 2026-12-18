"""Path analysis, summary generation and report formatting (text and JSON)."""

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class SegmentInfo:
    """A maximal run of consecutive stations served by the same line (travel order)."""

    line: str
    start: str
    end: str
    stations: list
    distance_meters: float

    @property
    def station_count(self):
        """Number of stations in the segment, including start and end."""
        return len(self.stations)


@dataclass
class TransferInfo:
    """A transfer point where the traveller changes from one line to another."""

    station: str
    from_line: str
    to_line: str

    @property
    def lines(self):
        """Unique line names involved in this transfer."""
        result = [self.from_line]
        if self.to_line not in result:
            result.append(self.to_line)
        return result


@dataclass
class PathAnalysis:
    """Complete analysis of a computed route."""

    origin: str
    destination: str
    mode: str
    timestamp: str
    stations_end_to_start: list
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    total_distance_meters: float = 0.0
    fare_yuan: int = 0
    transfer_count: int = 0
    estimated_time_minutes: float = 0.0
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


@dataclass
class PathSummary:
    """Key figures extracted from a path analysis."""

    total_distance_meters: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A rendered report."""

    format: str
    content: str
    output_file: Optional[str] = None


def analyze_path(system, origin, destination, mode, nodes, edges,
                 max_transfers=None, line_preference=None):
    """Analyse a route given as backtracked vertices and edges.

    Args:
        system: SubwaySystem providing station names.
        origin: Official origin station name.
        destination: Official destination station name.
        mode: Query mode string.
        nodes: Station numbers [target, ..., source] (end to start).
        edges: Edges [edge into target, ..., edge out of source] (end to start).
        max_transfers: Optional transfer limit used for the query.
        line_preference: Optional preferred line used for the query.

    Returns:
        PathAnalysis object.
    """
    if not edges:
        raise ValueError("Path contains no edges")

    stations_end_to_start = [system.name_of(v) for v in nodes]
    travel_names = list(reversed(stations_end_to_start))
    travel_edges = list(reversed(edges))
    total = sum(edge.weight for edge in travel_edges)

    segments = []
    start = 0
    for idx, edge in enumerate(travel_edges):
        is_last = idx == len(travel_edges) - 1
        if is_last or travel_edges[idx + 1].line != edge.line:
            seg_edges = travel_edges[start:idx + 1]
            segments.append(SegmentInfo(
                line=edge.line,
                start=travel_names[start],
                end=travel_names[idx + 1],
                stations=travel_names[start:idx + 2],
                distance_meters=sum(e.weight for e in seg_edges),
            ))
            start = idx + 1

    transfers = []
    for i in range(len(segments) - 1):
        transfers.append(TransferInfo(
            station=segments[i].end,
            from_line=segments[i].line,
            to_line=segments[i + 1].line,
        ))

    lines = []
    for seg in segments:
        if seg.line not in lines:
            lines.append(seg.line)

    transfer_count = len(transfers)
    return PathAnalysis(
        origin=origin,
        destination=destination,
        mode=mode,
        timestamp=datetime.now().isoformat(timespec="seconds"),
        stations_end_to_start=stations_end_to_start,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_meters=total,
        fare_yuan=Sum_money(total),
        transfer_count=transfer_count,
        estimated_time_minutes=calculate_estimated_time(total, transfer_count),
        max_transfers=max_transfers,
        line_preference=line_preference,
    )


def build_summary(analysis):
    """Extract the key summary figures from an analysis."""
    return PathSummary(
        total_distance_meters=analysis.total_distance_meters,
        total_fare_yuan=analysis.fare_yuan,
        transfer_count=analysis.transfer_count,
        estimated_time_minutes=analysis.estimated_time_minutes,
    )


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def format_text(analysis):
    """Render a console-friendly text report."""
    rule = "=" * 60
    out = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"Query time     : {analysis.timestamp}",
        f"Origin         : {analysis.origin}",
        f"Destination    : {analysis.destination}",
        f"Mode           : {analysis.mode}",
    ]
    if analysis.max_transfers is not None:
        out.append(f"Max transfers  : {analysis.max_transfers}")
    if analysis.line_preference:
        out.append(f"Line preference: {analysis.line_preference}")
    out.append("")
    out.append("Station sequence (end to start):")
    out.append("  " + " -> ".join(analysis.stations_end_to_start))
    out.append("")
    out.append("Route segments (start to end):")
    for index, seg in enumerate(analysis.segments, 1):
        out.append(f"  {index}. [{seg.line}] {seg.start} -> {seg.end}: "
                   f"{seg.station_count} stations, {format_distance(seg.distance_meters)}")
    out.append("")
    out.append("Transfer stations:")
    if analysis.transfers:
        for t in analysis.transfers:
            out.append(f"  - {t.station}: {t.from_line} -> {t.to_line} "
                       f"(lines: {', '.join(t.lines)})")
    else:
        out.append("  None")
    out.append(f"Lines involved : {', '.join(analysis.lines)}")
    out.append("")
    out.append(f"Total distance : {format_distance(analysis.total_distance_meters)}")
    out.append(f"Transfers      : {analysis.transfer_count}")
    out.append(f"Estimated time : {analysis.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {analysis.fare_yuan} yuan")
    out.append(rule)
    return "\n".join(out)


def format_json(analysis):
    """Render a structured JSON report for programmatic integration."""
    document = {
        "query": {
            "origin": analysis.origin,
            "destination": analysis.destination,
            "mode": analysis.mode,
            "timestamp": analysis.timestamp,
            "max_transfers": analysis.max_transfers,
            "line_preference": analysis.line_preference,
        },
        "path": {
            "stations_end_to_start": analysis.stations_end_to_start,
            "segments": [
                {
                    "line": seg.line,
                    "start": seg.start,
                    "end": seg.end,
                    "station_count": seg.station_count,
                    "distance_meters": round(seg.distance_meters, 1),
                    "stations": seg.stations,
                }
                for seg in analysis.segments
            ],
            "transfers": [
                {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
                for t in analysis.transfers
            ],
        },
        "distance_meters": round(analysis.total_distance_meters, 1),
        "distance_km": round(analysis.total_distance_meters / 1000.0, 3),
        "fare_yuan": analysis.fare_yuan,
        "estimated_time_minutes": round(analysis.estimated_time_minutes, 1),
        "transfer_count": analysis.transfer_count,
        "involved_lines": analysis.lines,
    }
    return json.dumps(document, ensure_ascii=False, indent=2)


def build_report(analysis, output_format="text"):
    """Render an analysis in the requested format ('text' or 'json')."""
    if output_format == "json":
        return Report(format="json", content=format_json(analysis))
    if output_format == "text":
        return Report(format="text", content=format_text(analysis))
    raise ValueError(f"Unsupported output format: {output_format}")


def export_report(report, output_file):
    """Append a rendered report to a file, creating parent directories as needed.

    Returns:
        The output file path.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")
    report.output_file = output_file
    return output_file
