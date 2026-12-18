"""Path visualization, summary generation and report export."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List

try:  # when imported as part of the ``src`` package
    from .fare_calculator import Sum_money, calculate_estimated_time
    from .pathfinding import PathfindingConfig, Route
except ImportError:  # when the src/ directory itself is on sys.path
    from fare_calculator import Sum_money, calculate_estimated_time
    from pathfinding import PathfindingConfig, Route


@dataclass
class PathSummary:
    """Key information extracted from a route."""

    total_distance_m: int
    total_distance_km: float
    fare: int
    transfer_count: int
    estimated_time_min: float
    involved_lines: List[str]


@dataclass
class QueryResult:
    """A computed route together with its summary, segments and config."""

    route: Route
    summary: PathSummary
    segments: List[Dict[str, Any]]
    config: PathfindingConfig


def format_distance(meters: int) -> str:
    """Format a distance: meters for short distances, kilometers otherwise."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km"


def format_distance_detailed(meters: int) -> str:
    """Format a distance showing both meters and kilometers for long trips."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_segments(route: Route) -> List[Dict[str, Any]]:
    """Group consecutive edges on the same line into line segments."""
    names = route.station_names
    edges = route.edges
    if not edges:
        return []

    segments: List[Dict[str, Any]] = []
    current_line = edges[0].line
    seg_from = 0
    for i in range(1, len(edges)):
        if edges[i].line != current_line:
            segments.append({
                "line": current_line,
                "from": names[seg_from],
                "to": names[i],
                "station_count": i - seg_from + 1,
            })
            current_line = edges[i].line
            seg_from = i
    segments.append({
        "line": current_line,
        "from": names[seg_from],
        "to": names[-1],
        "station_count": len(edges) - seg_from + 1,
    })
    return segments


def summarize(route: Route) -> PathSummary:
    """Extract total distance, fare, transfers and estimated time."""
    fare = Sum_money(route.distance_m)
    minutes = calculate_estimated_time(route.distance_m, route.transfer_count)
    return PathSummary(
        total_distance_m=route.distance_m,
        total_distance_km=round(route.distance_m / 1000.0, 3),
        fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_min=round(minutes, 1),
        involved_lines=list(route.lines),
    )


def make_result(route: Route, config: PathfindingConfig) -> QueryResult:
    """Create a :class:`QueryResult` from a route."""
    return QueryResult(route=route, summary=summarize(route),
                       segments=build_segments(route), config=config)


def render_text(result: QueryResult) -> str:
    """Render a console-formatted report."""
    r = result.route
    s = result.summary
    cfg = result.config
    bar = "=" * 60
    out: List[str] = [
        bar,
        "Beijing Subway Fare Query",
        bar,
        f"From: {r.start}",
        f"To: {r.end}",
        f"Mode: {cfg.mode}",
        f"Max transfers: {cfg.max_transfers if cfg.max_transfers is not None else 'unlimited'}",
        f"Line preference: {', '.join(cfg.preferred_lines) or 'none'}",
        f"Total distance: {format_distance_detailed(s.total_distance_m)}",
        f"Transfers: {s.transfer_count}",
        f"Estimated time: {s.estimated_time_min:.1f} min",
        f"Involved lines: {', '.join(s.involved_lines) or '-'}",
        f"Fare: {s.fare} yuan",
        "-" * 60,
        "Line segments:",
    ]
    for i, seg in enumerate(result.segments, 1):
        out.append(f"  {i}. [{seg['line']}] {seg['from']} -> {seg['to']} "
                   f"({seg['station_count']} stations)")

    out.append("Transfer stations:")
    if r.transfer_stations:
        for t in r.transfer_stations:
            out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']}")
    else:
        out.append("  (none, direct ride)")

    out.append("Station sequence:")
    out.append(" -> ".join(r.station_names))
    out.append(bar)
    return "\n".join(out)


def to_dict(result: QueryResult) -> Dict[str, Any]:
    """Build the structured (JSON-serialisable) representation of a result."""
    r = result.route
    s = result.summary
    cfg = result.config
    return {
        "query": {
            "start": r.start,
            "end": r.end,
            "mode": cfg.mode,
            "max_transfers": cfg.max_transfers,
            "line_preference": cfg.preferred_lines,
        },
        "path": r.station_names,
        "segments": result.segments,
        "distance": {
            "meters": s.total_distance_m,
            "kilometers": s.total_distance_km,
        },
        "fare": s.fare,
        "estimated_time_minutes": s.estimated_time_min,
        "transfer_count": s.transfer_count,
        "transfers": r.transfer_stations,
        "involved_lines": s.involved_lines,
    }


def render_json(result: QueryResult, indent: int = 2) -> str:
    """Render the structured report as a JSON string."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=indent)
