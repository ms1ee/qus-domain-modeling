"""Path visualization, summary generation and report export."""

import json
from dataclasses import dataclass

from src.fare_calculator import Sum_money, calculate_estimated_time
from src.models import Route

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a route.

    Attributes:
        total_distance_km: total distance in kilometers.
        total_fare: total fare in yuan.
        transfer_count: number of transfers.
        estimated_time: estimated travel time in minutes.
    """

    total_distance_km: float
    total_fare: int
    transfer_count: int
    estimated_time: float


def transfer_details(station_names, edges) -> list:
    """Return transfer records: station where the line changes, and the two lines."""
    details = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            details.append({
                "station": station_names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })
    return details


def line_segments(station_names, edges) -> list:
    """Group consecutive edges served by the same line into segments."""
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            segments.append({
                "line": edges[start].line,
                "from": station_names[start],
                "to": station_names[i],
                "stations": i - start + 1,
            })
            start = i
    return segments


def build_route(network, station_numbers, edges) -> Route:
    """Build a Route from the station numbers and edges returned by ShortestPath.

    Args:
        network: the SubwayNetwork used for name lookups.
        station_numbers: station numbers from start to end.
        edges: Edge objects traversed between consecutive stations.
    """
    names = [network.name_of(n) for n in station_numbers]
    total = float(sum(e.weight for e in edges))
    transfers = transfer_details(names, edges)
    involved = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)
    estimated = calculate_estimated_time(total, len(transfers))
    return Route(
        station_sequence=names,
        total_distance=total,
        transfer_count=len(transfers),
        estimated_time=estimated,
        involved_lines=involved,
        transfer_details=transfers,
        segments=line_segments(names, edges),
    )


def summarize(route: Route) -> PathSummary:
    """Extract the summary (km distance, fare, transfers, time) from a route."""
    return PathSummary(
        total_distance_km=round(route.total_distance / 1000.0, 3),
        total_fare=Sum_money(route.total_distance),
        transfer_count=route.transfer_count,
        estimated_time=route.estimated_time,
    )


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(query: dict, route: Route, summary: PathSummary) -> str:
    """Render the console-formatted text report."""
    transfer_names = {t["station"] for t in route.transfer_details}
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']} | Max transfers: {query['max_transfers']} | "
               f"Line preference: {query['line_preference']}")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(route.station_sequence)} stations):")
    for i, name in enumerate(route.station_sequence, 1):
        marker = "  [transfer]" if name in transfer_names else ""
        out.append(f"  {i:>3}. {name}{marker}")
    out.append("Line segments:")
    for seg in route.segments:
        out.append(f"  {seg['line']}: {seg['from']} -> {seg['to']} ({seg['stations']} stations)")
    out.append(f"Total distance: {format_distance(route.total_distance)}")
    out.append(f"Transfers: {route.transfer_count}")
    for t in route.transfer_details:
        out.append(f"  - At {t['station']}: {t['from_line']} -> {t['to_line']}")
    out.append("Lines involved: " + (", ".join(route.involved_lines) or "none"))
    out.append(f"Estimated time: {route.estimated_time:.1f} minutes")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(query: dict, route: Route, summary: PathSummary) -> str:
    """Render the structured JSON report."""
    payload = {
        "query": query,
        "path": route.station_sequence,
        "distance_m": round(route.total_distance, 2),
        "distance_km": summary.total_distance_km,
        "fare_yuan": summary.total_fare,
        "estimated_time_minutes": route.estimated_time,
        "transfer_count": route.transfer_count,
        "transfers": route.transfer_details,
        "involved_lines": route.involved_lines,
        "segments": route.segments,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_report(fmt: str, query: dict, route: Route) -> str:
    """Render a report in the requested format ("text" or "json")."""
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"unsupported format '{fmt}'")
    summary = summarize(route)
    if fmt == "json":
        return format_json(query, route, summary)
    return format_text(query, route, summary)


def export_report(content: str, output_file: str) -> None:
    """Write report content to a file (UTF-8). Raises OSError on failure."""
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")
