"""Path summary generation and report rendering (text and JSON)."""

import json
from typing import Any, Dict, List

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Route
from network import SubwayNetwork
from models import Edge


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_route(network: SubwayNetwork, nodes: List[int], edges: List[Edge]) -> Route:
    """Build a Route with station names, segments, transfers and involved lines.

    Args:
        network: the subway network used to translate station numbers to names.
        nodes: station numbers along the path, start to end.
        edges: edges between consecutive nodes (len(nodes) - 1 items).
    """
    names = [network.name_of(n) for n in nodes]
    total = float(sum(e.distance for e in edges))

    lines: List[str] = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    transfers: List[tuple] = []
    segments: List[tuple] = []
    if edges:
        seg_line = edges[0].line
        seg_start = names[0]
        seg_distance = 0.0
        for i, edge in enumerate(edges):
            if edge.line != seg_line:
                segments.append((seg_line, seg_start, names[i], seg_distance))
                transfers.append((names[i], seg_line, edge.line))
                seg_line = edge.line
                seg_start = names[i]
                seg_distance = 0.0
            seg_distance += edge.distance
        segments.append((seg_line, seg_start, names[-1], seg_distance))

    return Route(
        station_sequence=names,
        total_distance=total,
        transfer_count=len(transfers),
        involved_lines=lines,
        transfers=transfers,
        segments=segments,
    )


def summarize(route: Route) -> PathSummary:
    """Extract the key figures (distance, fare, transfers, time) from a route.

    Raises:
        ValueError, TypeError: propagated from the fare calculation on bad input.
    """
    meters = float(route.total_distance)
    fare = Sum_money(meters)
    minutes = calculate_estimated_time(meters, route.transfer_count)
    return PathSummary(
        total_distance_meters=meters,
        total_distance_km=meters / 1000.0,
        total_fare=fare,
        transfer_count=route.transfer_count,
        estimated_time=minutes,
    )


class ReportFormatter:
    """Renders a query result as console text or as JSON."""

    SUPPORTED_FORMATS = ("text", "json")

    def __init__(self, format: str = "text") -> None:
        if format not in self.SUPPORTED_FORMATS:
            raise ValueError(f"unsupported format '{format}', expected one of {self.SUPPORTED_FORMATS}")
        self.format = format

    def render(self, query: Dict[str, Any], route: Route, summary: PathSummary) -> str:
        """Render the report in the configured format."""
        if self.format == "json":
            return self._render_json(query, route, summary)
        return self._render_text(query, route, summary)

    def _render_text(self, query: Dict[str, Any], route: Route, summary: PathSummary) -> str:
        max_t = query.get("max_transfers")
        prefs = query.get("line_preference") or []
        out: List[str] = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query")
        out.append("=" * 60)
        out.append(f"Starting station : {query['start']}")
        out.append(f"Ending station   : {query['end']}")
        out.append(f"Query mode       : {query['mode']}")
        out.append(f"Max transfers    : {max_t if max_t is not None else 'unlimited'}")
        out.append(f"Line preference  : {', '.join(prefs) if prefs else 'none'}")
        out.append("")
        out.append(f"Station sequence ({len(route.station_sequence)} stations):")
        for i, name in enumerate(route.station_sequence, 1):
            out.append(f"  {i:>3}. {name}")
        out.append("")
        out.append("Line segments:")
        for i, (line, start, end, dist) in enumerate(route.segments, 1):
            out.append(f"  {i}. [{line}] {start} -> {end} ({format_distance(dist)})")
        out.append("Transfers:")
        if route.transfers:
            for station, from_line, to_line in route.transfers:
                out.append(f"  - {station}: {from_line} -> {to_line}")
        else:
            out.append("  none")
        out.append(f"Involved lines: {', '.join(route.involved_lines)}")
        out.append("")
        out.append(f"Total distance : {format_distance(summary.total_distance_meters)}")
        out.append(f"Transfer count : {summary.transfer_count}")
        out.append(f"Estimated time : {summary.estimated_time:.1f} minutes")
        out.append(f"Fare: {summary.total_fare} yuan")
        return "\n".join(out)

    def _render_json(self, query: Dict[str, Any], route: Route, summary: PathSummary) -> str:
        payload = {
            "query": {
                "start": query["start"],
                "end": query["end"],
                "mode": query["mode"],
                "max_transfers": query.get("max_transfers"),
                "line_preference": query.get("line_preference") or [],
            },
            "path": route.station_sequence,
            "distance": {
                "meters": round(summary.total_distance_meters, 2),
                "kilometers": round(summary.total_distance_km, 3),
            },
            "fare": summary.total_fare,
            "estimated_time_minutes": round(summary.estimated_time, 2),
            "transfer_count": summary.transfer_count,
            "involved_lines": route.involved_lines,
            "transfers": [
                {"station": s, "from_line": f, "to_line": t} for s, f, t in route.transfers
            ],
            "segments": [
                {"line": l, "start": s, "end": e, "distance_meters": d}
                for l, s, e, d in route.segments
            ],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
