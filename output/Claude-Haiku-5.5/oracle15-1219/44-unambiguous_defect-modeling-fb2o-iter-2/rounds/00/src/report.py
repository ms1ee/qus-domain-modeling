"""
Path visualization and report export.

Builds a ``RouteResult`` from a computed path and renders it either as
console-formatted text or as a structured JSON document.
"""

import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Sequence

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge, Transfer

METERS_PER_KM = 1000.0


@dataclass
class PathSummary:
    """Key figures summarising a route."""

    total_distance_km: float
    fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Segment:
    """A continuous ride on one line within a route."""

    line: str
    start_station: str
    end_station: str
    distance: int
    sections: int


@dataclass
class RouteResult:
    """Complete result of a path query ready for rendering."""

    query: Dict[str, Any]
    stations: List[str]
    transfers: List[Transfer]
    segments: List[Segment]
    lines: List[str]
    total_distance_m: int
    summary: PathSummary


def build_summary(distance_m: float, transfer_count: int) -> PathSummary:
    """Compute distance (km), fare, transfer count and estimated time."""
    return PathSummary(
        total_distance_km=round(distance_m / METERS_PER_KM, 3),
        fare=Sum_money(distance_m),
        transfer_count=transfer_count,
        estimated_time_minutes=calculate_estimated_time(distance_m, transfer_count),
    )


def build_route_result(station_names: Sequence[str], edges: Sequence[Edge],
                       query: Dict[str, Any]) -> RouteResult:
    """
    Assemble a RouteResult from an ordered station path and its edges.

    Args:
        station_names: Ordered official station names (source first).
        edges: Traversed edges; ``len(edges) == len(station_names) - 1``.
        query: Query information (start, end, mode, max_transfers, line_preference).

    Raises:
        ValueError: If the path and edges are inconsistent.
    """
    if len(station_names) != len(edges) + 1:
        raise ValueError("Inconsistent path: stations and edges do not match")

    transfers: List[Transfer] = []
    segments: List[Segment] = []
    lines: List[str] = []

    for i, edge in enumerate(edges):
        if i > 0 and edges[i - 1].line != edge.line:
            transfers.append(Transfer(station_names[i], edges[i - 1].line, edge.line))
        if not segments or segments[-1].line != edge.line:
            segments.append(Segment(edge.line, station_names[i], station_names[i + 1],
                                    edge.distance, 1))
        else:
            seg = segments[-1]
            seg.end_station = station_names[i + 1]
            seg.distance += edge.distance
            seg.sections += 1
        if edge.line not in lines:
            lines.append(edge.line)

    total = sum(e.distance for e in edges)
    summary = build_summary(total, len(transfers))
    return RouteResult(
        query=dict(query),
        stations=list(station_names),
        transfers=transfers,
        segments=segments,
        lines=lines,
        total_distance_m=total,
        summary=summary,
    )


def render_text(result: RouteResult) -> str:
    """Render the route as console-formatted text."""
    q = result.query
    s = result.summary
    out: List[str] = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {q.get('start')}    To: {q.get('end')}")
    max_tr = q.get("max_transfers")
    pref = q.get("line_preference")
    out.append(
        f"Mode: {q.get('mode')} | Max transfers: {max_tr if max_tr is not None else 'unlimited'}"
        f" | Line preference: {pref or 'none'}"
    )
    out.append("-" * 60)
    out.append(f"Route ({len(result.stations)} stations):")
    for idx, name in enumerate(result.stations, 1):
        out.append(f"  {idx:>3}. {name}")
    out.append("-" * 60)
    out.append("Line segments:")
    for seg in result.segments:
        out.append(
            f"  [{seg.line}] {seg.start_station} -> {seg.end_station} "
            f"({seg.sections} section(s), {seg.distance} m)"
        )
    out.append("Transfers:")
    if result.transfers:
        for t in result.transfers:
            out.append(f"  - At {t.station_name}: {t.from_line} -> {t.to_line}")
    else:
        out.append("  None (single line trip)")
    out.append("-" * 60)
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append(
        f"Total distance: {result.total_distance_m} m ({s.total_distance_km:.2f} km)"
    )
    out.append(f"Transfers: {s.transfer_count}")
    out.append(f"Estimated time: {s.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {s.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(result: RouteResult) -> str:
    """Render the route as a structured JSON document."""
    s = result.summary
    document = {
        "query": {
            "start": result.query.get("start"),
            "end": result.query.get("end"),
            "mode": result.query.get("mode"),
            "max_transfers": result.query.get("max_transfers"),
            "line_preference": result.query.get("line_preference"),
        },
        "path": {
            "stations": result.stations,
            "station_count": len(result.stations),
            "segments": [asdict(seg) for seg in result.segments],
        },
        "distance": {
            "meters": result.total_distance_m,
            "kilometers": s.total_distance_km,
        },
        "fare": s.fare,
        "estimated_time_minutes": s.estimated_time_minutes,
        "transfer_count": s.transfer_count,
        "transfers": [asdict(t) for t in result.transfers],
        "lines": result.lines,
    }
    return json.dumps(document, ensure_ascii=False, indent=2)


def format_result(result: RouteResult, fmt: str) -> str:
    """
    Render a result in the requested format.

    Args:
        result: The route result.
        fmt: ``"text"`` or ``"json"``.

    Raises:
        ValueError: If the format is unsupported.
    """
    if fmt == "text":
        return render_text(result)
    if fmt == "json":
        return render_json(result)
    raise ValueError(f"Unsupported output format '{fmt}'")
