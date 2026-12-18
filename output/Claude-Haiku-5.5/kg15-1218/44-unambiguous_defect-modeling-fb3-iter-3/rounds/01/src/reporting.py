"""Path visualisation, summary generation and report export (text and JSON)."""

import json
from dataclasses import dataclass, field
from datetime import datetime

from fare_calculator import Sum_money, calculate_estimated_time

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class Query:
    """A passenger query."""

    start_station: str
    end_station: str
    mode: str
    timestamp: datetime


@dataclass
class Route:
    """A computed route.

    Attributes:
        station_sequence: Station names from start to end.
        total_distance_meters: Total riding distance in meters.
        transfer_count: Number of transfers.
        involved_lines: Unique line names in order of use.
        segments: list of [line name, station names] riding segments.
        transfer_stations: list of dicts with ``station``, ``from_line`` and ``to_line``.
    """

    station_sequence: list
    total_distance_meters: float
    transfer_count: int
    involved_lines: list
    segments: list = field(default_factory=list)
    transfer_stations: list = field(default_factory=list)


@dataclass
class PathSummary:
    """Key figures of a route."""

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class Report:
    """A generated report."""

    format: str
    content: str
    output_file: str = None


def build_route(network, nodes, edges):
    """Build a ``Route`` from station numbers and the edges between them.

    A transfer happens whenever two consecutive edges belong to different lines.
    """
    names = [network.name_of(number) for number in nodes]
    total = sum(edge.distance for edge in edges)
    involved = []
    segments = []
    transfers = []
    previous_line = None
    for i, edge in enumerate(edges):
        if edge.line not in involved:
            involved.append(edge.line)
        if previous_line is None:
            segments.append([edge.line, [names[i], names[i + 1]]])
        elif edge.line != previous_line:
            transfers.append({
                "station": names[i],
                "from_line": previous_line,
                "to_line": edge.line,
            })
            segments.append([edge.line, [names[i], names[i + 1]]])
        else:
            segments[-1][1].append(names[i + 1])
        previous_line = edge.line
    return Route(
        station_sequence=names,
        total_distance_meters=float(total),
        transfer_count=len(transfers),
        involved_lines=involved,
        segments=segments,
        transfer_stations=transfers,
    )


def summarize(route):
    """Create a ``PathSummary`` (distance in km, fare, transfers and estimated time)."""
    fare = Sum_money(route.total_distance_meters)
    minutes = calculate_estimated_time(route.total_distance_meters, route.transfer_count)
    return PathSummary(
        total_distance_km=round(route.total_distance_meters / 1000.0, 3),
        total_fare=fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=minutes,
    )


def format_text(query, route, summary):
    """Return a console-formatted description of the route and its fare."""
    transfer_names = {t["station"] for t in route.transfer_stations}
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query.start_station} -> {query.end_station}")
    out.append(f"Mode: {query.mode}    Query time: {query.timestamp:%Y-%m-%d %H:%M:%S}")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for index, name in enumerate(route.station_sequence, start=1):
        marker = "  [transfer]" if name in transfer_names else ""
        out.append(f"  {index:>3}. {name}{marker}")
    out.append("")
    out.append("Line segments:")
    for line, stations in route.segments:
        out.append(f"  [{line}] {' -> '.join(stations)}")
    out.append("")
    out.append(f"Transfers: {route.transfer_count}")
    for transfer in route.transfer_stations:
        out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    out.append(f"Lines involved: {', '.join(route.involved_lines)}")
    out.append("")
    out.append(
        f"Total distance: {route.total_distance_meters:.0f} m "
        f"({summary.total_distance_km:.2f} km)"
    )
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(query, route, summary):
    """Return the route report as a JSON string for programmatic integration."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "timestamp": query.timestamp.isoformat(timespec="seconds"),
        },
        "path": route.station_sequence,
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": route.transfer_stations,
        "involved_lines": route.involved_lines,
        "segments": [{"line": line, "stations": stations} for line, stations in route.segments],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(query, route, summary, fmt="text"):
    """Generate a ``Report`` in the requested format ('text' or 'json')."""
    if fmt == "text":
        content = format_text(query, route, summary)
    elif fmt == "json":
        content = format_json(query, route, summary)
    else:
        raise ValueError(f"unsupported format '{fmt}', expected one of {', '.join(SUPPORTED_FORMATS)}")
    return Report(format=fmt, content=content)


def write_report(report, path):
    """Write the report content to a file (UTF-8), overwriting any previous content."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(report.content)
        if not report.content.endswith("\n"):
            handle.write("\n")
    report.output_file = path
    return report
