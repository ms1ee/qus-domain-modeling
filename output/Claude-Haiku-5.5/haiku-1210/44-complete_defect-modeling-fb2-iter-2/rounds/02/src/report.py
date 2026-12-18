"""Route assembly, path summaries, and report rendering/export."""

import json
from dataclasses import dataclass

from .fare_calculator import Sum_money, calculate_estimated_time
from .models import PathSummary, Route
from .pathfinding import ShortestPath

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathReport:
    """A rendered query result."""

    format: str
    content: str
    output_file: str = None


def build_route(graph, start, end, config=None):
    """Compute the route between two official station names.

    Returns a Route, or None if no route exists under the configuration.
    """
    source = graph.get_number(start)
    target = graph.get_number(end)
    if source is None or target is None:
        raise ValueError("Unknown station name")
    search = ShortestPath(graph, source, config)
    if not search.has_path_to(target):
        return None

    nodes, edges = search.path_with_edges(target)
    names = [graph.get_name(number) for number in nodes]

    segments = []
    transfers = []
    for i, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            if segments:
                transfers.append({
                    "station": names[i],
                    "from_line": segments[-1]["line"],
                    "to_line": edge.line,
                })
            segments.append({
                "line": edge.line,
                "start": names[i],
                "end": names[i + 1],
                "stations": [names[i]],
                "distance_m": 0.0,
            })
        segment = segments[-1]
        segment["end"] = names[i + 1]
        segment["stations"].append(names[i + 1])
        segment["distance_m"] += edge.weight

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    total_distance = sum(edge.weight for edge in edges)
    transfer_count = search.get_transfer_count(target)
    estimated = calculate_estimated_time(total_distance, transfer_count)
    return Route(
        start=start,
        end=end,
        stations=names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance_m=total_distance,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated,
    )


def build_summary(route):
    """Extract the key figures of a route (distance, fare, transfers, time)."""
    return PathSummary(
        total_distance_km=route.total_distance_m / 1000.0,
        total_fare_yuan=Sum_money(route.total_distance_m),
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time_minutes,
    )


def format_distance(meters):
    """Show short distances in meters and long ones in kilometers, with both units."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def render_text(route, summary, mode):
    """Render a console-friendly text report."""
    out = []
    out.append("=" * 60)
    out.append(f"Route: {route.start} -> {route.end}")
    out.append(f"Query mode: {mode}")
    out.append("-" * 60)
    out.append(f"Station sequence ({len(route.stations)} stations):")
    for index, name in enumerate(route.stations, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("-" * 60)
    out.append("Line segments:")
    for index, segment in enumerate(route.segments, 1):
        stops = len(segment["stations"]) - 1
        out.append(f"  {index}. [{segment['line']}] {segment['start']} -> {segment['end']} "
                   f"({stops} stops, {format_distance(segment['distance_m'])})")
    out.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> "
                       f"{transfer['to_line']}")
    else:
        out.append("  None (direct ride)")
    out.append("-" * 60)
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(route.total_distance_m)}")
    out.append(f"Transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.0f} min")
    out.append(f"Fare: {summary.total_fare_yuan} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json_data(route, summary, mode):
    """Build the structured (JSON-serialisable) representation of a query result."""
    return {
        "query": {"start": route.start, "end": route.end, "mode": mode},
        "path": list(route.stations),
        "distance_meters": round(route.total_distance_m, 2),
        "distance_km": round(summary.total_distance_km, 3),
        "fare": summary.total_fare_yuan,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "lines": list(route.lines),
        "transfers": [dict(t) for t in route.transfers],
        "segments": [
            {
                "line": s["line"],
                "start": s["start"],
                "end": s["end"],
                "stations": list(s["stations"]),
                "distance_meters": round(s["distance_m"], 2),
            }
            for s in route.segments
        ],
    }


def render_report(route, summary, mode, fmt="text"):
    """Render a PathReport in the requested format ('text' or 'json')."""
    if fmt == "text":
        content = render_text(route, summary, mode)
    elif fmt == "json":
        content = json.dumps(render_json_data(route, summary, mode),
                             ensure_ascii=False, indent=2)
    else:
        raise ValueError(f"Unsupported format '{fmt}'")
    return PathReport(format=fmt, content=content)


def export_report(report, output_file):
    """Append a rendered report to a file.

    Text reports are appended as blocks; JSON reports are appended as one compact
    JSON document per line (JSON Lines), so repeated queries stay parseable.
    """
    if report.format == "json":
        payload = json.dumps(json.loads(report.content), ensure_ascii=False)
    else:
        payload = report.content
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(payload + "\n")
    report.output_file = output_file
    return report
