"""Route construction, path summary and report generation (text, JSON, file export)."""

import json
from dataclasses import dataclass, field

from src.fare_calculator import Sum_money, calculate_estimated_time, FareCalculationError
from src.models import Edge, Query

REPORT_SEPARATOR = "-" * 60


@dataclass
class TransferInfo:
    """A transfer event: passengers change from one line to another at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Segment:
    """A continuous ride on one line."""

    line: str
    start: str
    end: str
    stops: int = 0
    distance: float = 0.0


@dataclass
class Route:
    """A computed journey."""

    station_sequence: list[str]
    total_distance: float
    transfer_count: int
    transfers: list[TransferInfo] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report."""

    format: str
    output_file: str | None
    content: str


def build_route(station_numbers: list[int], edges: list[Edge], number_to_name: dict[int, str]) -> Route:
    """Convert a path (station numbers and edges) into a Route with segments and transfers."""
    names = [number_to_name[n] for n in station_numbers]
    segments: list[Segment] = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(
                line=edge.line,
                start=names[index],
                end=names[index + 1],
                stops=1,
                distance=edge.weight,
            ))
        else:
            current = segments[-1]
            current.end = names[index + 1]
            current.stops += 1
            current.distance += edge.weight

    transfers = [
        TransferInfo(segments[i].end, segments[i].line, segments[i + 1].line)
        for i in range(len(segments) - 1)
    ]
    lines: list[str] = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    total = sum(edge.weight for edge in edges)
    return Route(
        station_sequence=names,
        total_distance=float(total),
        transfer_count=len(transfers),
        transfers=transfers,
        segments=segments,
        lines=lines,
    )


def summarize(route: Route) -> PathSummary:
    """Extract distance (km), fare, transfers and estimated time from a route."""
    try:
        fare = Sum_money(route.total_distance)
    except FareCalculationError:
        raise
    estimated = calculate_estimated_time(route.total_distance, route.transfer_count)
    return PathSummary(
        total_distance_km=round(route.total_distance / 1000.0, 3),
        fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=estimated,
    )


def _query_dict(query: Query) -> dict:
    return {
        "start_station": query.start_station,
        "end_station": query.end_station,
        "mode": query.mode,
        "max_transfers": query.max_transfers,
        "line_preference": query.preferred_lines,
    }


def format_text(query: Query, route: Route, summary: PathSummary) -> str:
    """Console-formatted report with path details, segments, transfers and fare."""
    out: list[str] = []
    out.append("=== Beijing Subway Fare Report ===")
    out.append(f"Query: {query.start_station} -> {query.end_station}")
    max_t = "no limit" if query.max_transfers is None else str(query.max_transfers)
    pref = ", ".join(query.preferred_lines) if query.preferred_lines else "none"
    out.append(f"Mode: {query.mode} | Max transfers: {max_t} | Line preference: {pref}")
    out.append("")
    out.append(f"Route ({len(route.station_sequence)} stations):")
    for index, name in enumerate(route.station_sequence, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")
    out.append("Line segments:")
    for segment in route.segments:
        out.append(
            f"  [{segment.line}] {segment.start} -> {segment.end} "
            f"({segment.stops} stop(s), {segment.distance:.0f} m)"
        )
    out.append("")
    if route.transfers:
        out.append(f"Transfers ({len(route.transfers)}):")
        for transfer in route.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("Transfers: none")
    out.append(f"Lines involved: {', '.join(route.lines) if route.lines else 'none'}")
    out.append("")
    out.append(
        f"Total distance: {route.total_distance:.0f} m ({summary.total_distance_km:.2f} km)"
    )
    out.append(f"Transfer count: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.fare} yuan")
    return "\n".join(out)


def format_json(query: Query, route: Route, summary: PathSummary) -> str:
    """Structured JSON report for programmatic integration."""
    payload = {
        "query": _query_dict(query),
        "path": route.station_sequence,
        "distance": {
            "meters": route.total_distance,
            "kilometers": summary.total_distance_km,
        },
        "fare": summary.fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": route.lines,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start": s.start,
                "end": s.end,
                "stops": s.stops,
                "distance_meters": s.distance,
            }
            for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(query: Query, route: Route, summary: PathSummary, fmt: str = "text",
                 output_file: str | None = None) -> PathReport:
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        content = format_json(query, route, summary)
    elif fmt == "text":
        content = format_text(query, route, summary)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return PathReport(format=fmt, output_file=output_file, content=content)


def write_report(report: PathReport) -> str:
    """Append a rendered report to its output file. Returns the file path."""
    if not report.output_file:
        raise ValueError("Report has no output file configured")
    with open(report.output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n" + REPORT_SEPARATOR + "\n")
    return report.output_file
