"""Path visualization, summary generation and report export.

Produces a console text report or a structured JSON report for a computed
route, and can write reports to a file.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
VALID_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass(frozen=True)
class TransferDetail:
    """A transfer (line change) at a station."""

    station: str
    from_line: str
    to_line: str
    lines_at_station: tuple


@dataclass(frozen=True)
class LineSegment:
    """A maximal run of consecutive edges on the same line."""

    line: str
    start_station: str
    end_station: str
    section_count: int


@dataclass
class PathSummary:
    """Key figures of a route."""

    total_distance_meters: float
    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report.

    Attributes:
        format: ``text`` or ``json``.
        content: Rendered content (text, or indented JSON).
        output_file_path: File the report was written to, if any.
        data: Structured data behind the report.
    """

    format: str
    content: str
    output_file_path: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)


def find_transfers(stations: Sequence[str], edges: Sequence[Edge],
                   station_lines: Optional[Mapping[str, List[str]]] = None) -> List[TransferDetail]:
    """Identify transfer stations along a route.

    A transfer occurs at ``stations[i]`` when the edge before it and the edge
    after it belong to different lines.
    """
    transfers: List[TransferDetail] = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        next_line = edges[index].line
        if previous_line == next_line:
            continue
        station = stations[index]
        lines_at: tuple = ()
        if station_lines is not None:
            lines_at = tuple(station_lines.get(station, []))
        if not lines_at:
            lines_at = (previous_line, next_line)
        transfers.append(TransferDetail(station, previous_line, next_line, lines_at))
    return transfers


def build_segments(stations: Sequence[str], edges: Sequence[Edge]) -> List[LineSegment]:
    """Group the route into per-line segments."""
    segments: List[LineSegment] = []
    if not edges:
        return segments
    start = 0
    for index in range(1, len(edges) + 1):
        if index == len(edges) or edges[index].line != edges[start].line:
            segments.append(LineSegment(
                line=edges[start].line,
                start_station=stations[start],
                end_station=stations[index],
                section_count=index - start,
            ))
            start = index
    return segments


def involved_lines(edges: Sequence[Edge]) -> List[str]:
    """Return the distinct lines used by a route, in order of first use."""
    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)
    return lines


def summarize_path(stations: Sequence[str], edges: Sequence[Edge]) -> PathSummary:
    """Compute total distance, fare, transfers and estimated time of a route."""
    total = float(sum(edge.distance for edge in edges))
    transfers = len(find_transfers(stations, edges))
    return PathSummary(
        total_distance_meters=total,
        total_distance_km=round(total / 1000.0, 3),
        total_fare=Sum_money(total),
        transfer_count=transfers,
        estimated_time_minutes=calculate_estimated_time(total, transfers),
    )


def _render_text(query: Mapping[str, Any], stations: Sequence[str], edges: Sequence[Edge],
                 summary: PathSummary, transfers: List[TransferDetail],
                 segments: List[LineSegment]) -> str:
    """Render the console text report."""
    transfer_indexes: Set[int] = {i for i in range(1, len(edges))
                                  if edges[i - 1].line != edges[i].line}
    max_text = "no limit" if query.get("max_transfers") is None else str(query["max_transfers"])
    preferences = query.get("line_preference") or []
    out: List[str] = [
        "Beijing Subway Fare Report",
        "=" * 40,
        f"From: {query.get('start')}",
        f"To: {query.get('end')}",
        f"Mode: {query.get('mode')}",
        f"Max transfers: {max_text}",
        f"Line preference: {', '.join(preferences) if preferences else 'none'}",
        "",
        f"Station sequence ({len(stations)} stations):",
    ]
    for index, name in enumerate(stations):
        marker = "  [transfer]" if index in transfer_indexes else ""
        out.append(f"  {index + 1:>3}. {name}{marker}")

    out.append("")
    out.append("Line segments:")
    for segment in segments:
        out.append(f"  {segment.line}: {segment.start_station} -> {segment.end_station} "
                   f"({segment.section_count} section(s))")

    out.append("")
    out.append(f"Transfers: {len(transfers)}")
    if transfers:
        for transfer in transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line} "
                       f"(lines at station: {', '.join(transfer.lines_at_station)})")
    else:
        out.append("  none")

    lines_used = involved_lines(edges)
    out.append(f"Lines involved: {', '.join(lines_used) if lines_used else 'none'}")
    out.append("")
    out.append(f"Total distance: {summary.total_distance_meters:.0f} m "
               f"({summary.total_distance_km:.2f} km)")
    out.append(f"Estimated travel time: {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    return "\n".join(out)


def build_report(query: Mapping[str, Any], stations: Sequence[str], edges: Sequence[Edge],
                 fmt: str = FORMAT_TEXT,
                 station_lines: Optional[Mapping[str, List[str]]] = None) -> PathReport:
    """Build a report for a computed route.

    Args:
        query: Query information (start, end, mode, max_transfers, line_preference).
        stations: Station names from start to end.
        edges: Edges traversed between consecutive stations.
        fmt: ``text`` or ``json``.
        station_lines: Optional mapping station -> lines, used for transfer details.

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt not in VALID_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}'")

    summary = summarize_path(stations, edges)
    transfers = find_transfers(stations, edges, station_lines)
    segments = build_segments(stations, edges)
    lines_used = involved_lines(edges)

    data: Dict[str, Any] = {
        "query": {
            "start": query.get("start"),
            "end": query.get("end"),
            "mode": query.get("mode"),
            "max_transfers": query.get("max_transfers"),
            "line_preference": list(query.get("line_preference") or []),
        },
        "path": list(stations),
        "distance_meters": summary.total_distance_meters,
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": lines_used,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line,
             "lines_at_station": list(t.lines_at_station)}
            for t in transfers
        ],
        "segments": [
            {"line": s.line, "start": s.start_station, "end": s.end_station,
             "sections": s.section_count}
            for s in segments
        ],
    }

    if fmt == FORMAT_JSON:
        content = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        content = _render_text(query, stations, edges, summary, transfers, segments)
    return PathReport(format=fmt, content=content, data=data)


def write_report(report: PathReport, path: str, append: bool = False) -> str:
    """Write a report to a file.

    Text reports are written as rendered. JSON reports are written as one
    compact JSON object per line (JSON Lines), so that several queries can be
    appended to the same file.

    Returns:
        The path written to.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if report.format == FORMAT_JSON:
        payload = json.dumps(report.data, ensure_ascii=False) + "\n"
    else:
        payload = report.content + "\n\n"
    with open(path, "a" if append else "w", encoding="utf-8") as handle:
        handle.write(payload)
    report.output_file_path = path
    return path
