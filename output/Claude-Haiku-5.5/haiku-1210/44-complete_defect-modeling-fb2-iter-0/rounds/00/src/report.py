"""Path report generation (console text and JSON) and path summaries."""

import json
from dataclasses import dataclass

from models import Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathReport:
    """A generated report of a query result."""

    format: str
    content: str
    fare: int


def format_distance(meters: float) -> str:
    """Format a distance using meters for short and kilometers for long distances."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_summary(route: Route, fare: int) -> dict:
    """Extract the key figures of a route: distance, fare, transfers, time, lines."""
    return {
        "total_distance_meters": round(route.total_distance_meters, 2),
        "total_distance_km": round(route.total_distance_meters / 1000.0, 3),
        "fare": fare,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": route.estimated_time_minutes,
        "involved_lines": list(route.involved_lines),
    }


def _format_text(query: dict, route: Route, fare: int) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append("Beijing Subway Fare Query")
    lines.append("=" * 60)
    lines.append(f"Starting station : {query['start_station']}")
    lines.append(f"Ending station   : {query['end_station']}")
    lines.append(f"Query mode       : {query['mode']}")
    max_t = query.get("max_transfers")
    lines.append(f"Max transfers    : {'unlimited' if max_t is None else max_t}")
    lines.append(f"Line preference  : {query.get('line_preference') or 'none'}")
    lines.append("")
    lines.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for index, name in enumerate(route.station_sequence, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments:")
    for segment in route.segments:
        lines.append(f"  [{segment.line}] {segment.start_station} -> {segment.end_station} "
                     f"({len(segment.stations) - 1} stops)")
    lines.append("")
    if route.transfers:
        lines.append("Transfers:")
        for transfer in route.transfers:
            lines.append(f"  - {transfer.station_name}: {' -> '.join(transfer.line_names)}")
    else:
        lines.append("Transfers: none")
    lines.append("")
    lines.append(f"Total distance   : {format_distance(route.total_distance_meters)}")
    lines.append(f"Transfer count   : {route.transfer_count}")
    lines.append(f"Estimated time   : {route.estimated_time_minutes:.1f} minutes")
    lines.append(f"Involved lines   : {', '.join(route.involved_lines)}")
    lines.append("")
    lines.append(f"Fare: {fare} yuan")
    return "\n".join(lines)


def _format_json(query: dict, route: Route, fare: int) -> str:
    summary = build_summary(route, fare)
    payload = {
        "query": {
            "start_station": query["start_station"],
            "end_station": query["end_station"],
            "mode": query["mode"],
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference"),
        },
        "path": list(route.station_sequence),
        "distance_meters": summary["total_distance_meters"],
        "distance_km": summary["total_distance_km"],
        "fare": fare,
        "estimated_time_minutes": route.estimated_time_minutes,
        "transfer_count": route.transfer_count,
        "involved_lines": summary["involved_lines"],
        "transfers": [
            {"station": t.station_name, "lines": list(t.line_names)} for t in route.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "start": s.start_station,
                "end": s.end_station,
                "stations": list(s.stations),
            }
            for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def create_report(query: dict, route: Route, fare: int, fmt: str = "text") -> PathReport:
    """Create a report in the requested format ("text" or "json").

    Args:
        query: Dictionary with ``start_station``, ``end_station``, ``mode``,
            ``max_transfers`` and ``line_preference``.
        route: The computed route.
        fare: The fare in yuan.
        fmt: Output format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"unsupported format '{fmt}'")
    if fmt == "json":
        content = _format_json(query, route, fare)
    else:
        content = _format_text(query, route, fare)
    return PathReport(format=fmt, content=content, fare=fare)
