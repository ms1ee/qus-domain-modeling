"""Path visualization and report export (console text and structured JSON)."""

import json
from dataclasses import dataclass
from typing import Optional

from route import Route

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)

_RULE = "=" * 60


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: the rendered report body.
    """

    format: str
    content: str


def summarize(route: Route) -> PathSummary:
    """Extract the summary (distance in km, fare, transfers, estimated time) of a route."""
    return PathSummary(
        total_distance_km=round(route.total_distance_km, 3),
        total_fare_yuan=route.fare_yuan,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_min,
    )


def _max_transfers_label(value: Optional[int]) -> str:
    return "unlimited" if value is None else str(value)


def render_text(route: Route, query_info: dict) -> str:
    """Render the route as console-formatted text."""
    lines = [
        _RULE,
        "Beijing Subway Fare Query",
        _RULE,
        f"Origin:          {route.origin}",
        f"Destination:     {route.destination}",
        f"Query mode:      {route.mode}",
        f"Max transfers:   {_max_transfers_label(query_info.get('max_transfers'))}",
        f"Line preference: {query_info.get('line_preference') or 'none'}",
        "",
        f"Station sequence ({len(route.stations)} stations):",
    ]

    transfer_at = {t.station_index: t for t in route.transfers}
    for idx, name in enumerate(route.stations):
        note = ""
        transfer = transfer_at.get(idx)
        if transfer is not None:
            note = f"  [transfer: {transfer.from_line} -> {transfer.to_line}]"
        lines.append(f"  {idx + 1:>3}. {name}{note}")

    lines.append("")
    lines.append("Line segments:")
    for number, segment in enumerate(route.segments, 1):
        lines.append(
            f"  {number}. {segment.line}: {segment.start} -> {segment.end} "
            f"({segment.hops} stop(s), {segment.distance_m:.0f} m)"
        )

    lines.append("")
    lines.append("Transfer stations:")
    if route.transfers:
        for transfer in route.transfers:
            lines.append(
                f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("  None (no line change)")

    lines.append("")
    lines.append(f"Lines involved: {', '.join(route.involved_lines) or 'none'}")
    lines.append(
        f"Total distance: {route.total_distance_m:.0f} m ({route.total_distance_km:.2f} km)"
    )
    lines.append(f"Transfer count: {route.transfer_count}")
    lines.append(f"Estimated time: {route.estimated_time_min:.1f} minutes")
    lines.append(f"Fare: {route.fare_yuan} yuan")
    lines.append(_RULE)
    return "\n".join(lines)


def render_json(route: Route, query_info: dict, indent: Optional[int] = 2) -> str:
    """Render the route as a JSON document for programmatic use."""
    summary = summarize(route)
    document = {
        "query": {
            "origin": route.origin,
            "destination": route.destination,
            "mode": route.mode,
            "max_transfers": query_info.get("max_transfers"),
            "line_preference": query_info.get("line_preference"),
        },
        "path": {
            "stations": route.stations,
            "station_count": len(route.stations),
        },
        "segments": [
            {
                "line": seg.line,
                "start": seg.start,
                "end": seg.end,
                "hops": seg.hops,
                "distance_m": round(seg.distance_m, 1),
            }
            for seg in route.segments
        ],
        "transfers": [
            {
                "station": t.station,
                "station_index": t.station_index,
                "from_line": t.from_line,
                "to_line": t.to_line,
            }
            for t in route.transfers
        ],
        "distance": {
            "meters": round(route.total_distance_m, 1),
            "kilometers": summary.total_distance_km,
        },
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "involved_lines": route.involved_lines,
        "summary": {
            "total_distance_km": summary.total_distance_km,
            "total_fare_yuan": summary.total_fare_yuan,
            "transfer_count": summary.transfer_count,
            "estimated_time_minutes": summary.estimated_time_minutes,
        },
    }
    return json.dumps(document, ensure_ascii=False, indent=indent)


def build_report(route: Route, query_info: dict, fmt: str = FORMAT_TEXT,
                 indent: Optional[int] = 2) -> PathReport:
    """Render a route in the requested format.

    Raises:
        ValueError: if the format is not supported.
    """
    if fmt == FORMAT_TEXT:
        return PathReport(FORMAT_TEXT, render_text(route, query_info))
    if fmt == FORMAT_JSON:
        return PathReport(FORMAT_JSON, render_json(route, query_info, indent=indent))
    raise ValueError(f"Unsupported format '{fmt}'. Choose from: {', '.join(SUPPORTED_FORMATS)}")
