"""Path visualisation, summary generation and report export (text and JSON)."""
import json

from models import Query, Report, Route


def format_distance(meters: float) -> str:
    """Format a distance: meters for short distances, kilometers for long ones.

    Both units are shown, e.g. ``850 m (0.850 km)`` or ``12.30 km (12300 m)``.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.3f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def group_segments(route: Route) -> list[dict]:
    """Group consecutive edges that share a line into travel segments."""
    segments: list[dict] = []
    current = None
    for i, edge in enumerate(route.edges):
        start = route.stations[i]
        end = route.stations[i + 1]
        if current is None or current["line"] != edge.line:
            current = {"line": edge.line, "start": start, "end": end,
                       "distance": 0.0, "stops": 0}
            segments.append(current)
        current["end"] = end
        current["distance"] += edge.distance
        current["stops"] += 1
    return segments


def generate_summary(route: Route) -> dict:
    """Extract key summary figures from a route."""
    return {
        "total_distance_km": round(route.total_distance_meters / 1000.0, 3),
        "total_fare": route.total_fare,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def format_text_report(query: Query, route: Route) -> str:
    """Render a console-friendly text report."""
    rule = "=" * 60
    out = [rule, "Beijing Subway Fare Report", rule]
    out.append(f"Query: {query.start_station} -> {query.end_station}")
    out.append(f"Mode: {query.mode}")
    if query.max_transfers is not None:
        out.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        out.append(f"Line preference: {query.line_preference}")
    out.append("")
    out.append(f"Station sequence ({len(route.stations)} stations):")
    out.append("  " + " -> ".join(route.stations))
    out.append("")
    out.append("Segments:")
    for index, seg in enumerate(group_segments(route), 1):
        out.append(f"  {index}. [{seg['line']}] {seg['start']} -> {seg['end']} "
                   f"({seg['stops']} stops, {format_distance(seg['distance'])})")
    out.append("")
    if route.transfers:
        out.append(f"Transfers ({len(route.transfers)}):")
        for transfer in route.transfers:
            out.append(f"  - {transfer.station_name}: {' -> '.join(transfer.line_names)}")
    else:
        out.append("Transfers: none")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append("")
    out.append(f"Total distance: {format_distance(route.total_distance_meters)}")
    out.append(f"Transfer count: {route.transfer_count}")
    out.append(f"Estimated time: {route.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {route.total_fare} yuan")
    out.append(rule)
    return "\n".join(out)


def format_json_report(query: Query, route: Route) -> str:
    """Render a structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": route.stations,
        "distance": {
            "meters": route.total_distance_meters,
            "kilometers": round(route.total_distance_meters / 1000.0, 3),
        },
        "fare": route.total_fare,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
        "transfer_count": route.transfer_count,
        "lines": route.lines,
        "transfers": [
            {"station": t.station_name, "lines": t.line_names} for t in route.transfers
        ],
        "segments": [
            {
                "line": seg["line"],
                "start": seg["start"],
                "end": seg["end"],
                "stops": seg["stops"],
                "distance_meters": seg["distance"],
            }
            for seg in group_segments(route)
        ],
        "summary": generate_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(query: Query, route: Route, fmt: str = "text") -> Report:
    """Generate a report in the requested format ('text' or 'json')."""
    if fmt == "text":
        return Report(format="text", content=format_text_report(query, route))
    if fmt == "json":
        return Report(format="json", content=format_json_report(query, route))
    raise ValueError(f"Unsupported output format '{fmt}'")
