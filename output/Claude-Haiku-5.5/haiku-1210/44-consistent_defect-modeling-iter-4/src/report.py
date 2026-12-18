"""Path summary and report generation (console text and JSON)."""

import json

try:
    from .models import PathReport, PathSummary
except ImportError:  # executed when src/ is on sys.path directly
    from models import PathReport, PathSummary

SUPPORTED_FORMATS = ("text", "json")


def format_distance(meters) -> str:
    """Meters for short distances, kilometers (with meters) for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def summarize_route(route) -> PathSummary:
    """Extract the key figures of a route."""
    return PathSummary(
        total_distance_m=float(route.total_distance),
        total_fare=route.fare,
        transfer_count=route.transfer_count,
        estimated_time_minutes=route.estimated_time,
    )


def _limit_text(value):
    return "unlimited" if value is None else str(value)


def format_text_report(route, query) -> str:
    """Render the route as console-friendly text."""
    summary = summarize_route(route)
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Report")
    out.append("=" * 60)
    out.append(f"Starting station: {query.start_station}")
    out.append(f"Ending station:   {query.end_station}")
    out.append(f"Query mode:       {query.mode}")
    out.append(f"Max transfers:    {_limit_text(query.max_transfers)}")
    out.append(f"Line preference:  {query.line_preference or 'none'}")
    out.append("")

    ordered = list(reversed(route.station_names))
    out.append(f"Station sequence (end to start, {len(ordered)} stations):")
    out.append("  " + " -> ".join(ordered))
    out.append("")

    out.append("Line segments (start to end):")
    for index, segment in enumerate(route.segments, 1):
        out.append(
            f"  {index}. {segment.line}: {segment.start_station} -> {segment.end_station} "
            f"({segment.station_count} stations, {format_distance(segment.distance)})")
    if not route.segments:
        out.append("  (no travel required)")
    out.append("")

    out.append("Transfers:")
    if not route.transfers:
        out.append("  None (direct journey)")
    for transfer in route.transfers:
        out.append(f"  - {transfer.station_name}: {', '.join(transfer.involved_lines)}")
    out.append("")

    out.append(f"Total distance: {format_distance(summary.total_distance_m)}")
    out.append(f"Number of transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.1f} minutes")
    out.append(f"Fare: {summary.total_fare} yuan")
    return "\n".join(out)


def format_json_report(route, query) -> str:
    """Render the route as JSON for programmatic use."""
    summary = summarize_route(route)
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(reversed(route.station_names)),
        "path_order": "end_to_start",
        "distance_meters": summary.total_distance_m,
        "distance_km": round(summary.total_distance_m / 1000.0, 3),
        "fare": summary.total_fare,
        "estimated_time_minutes": round(summary.estimated_time_minutes, 2),
        "transfer_count": summary.transfer_count,
        "transfers": [
            {"station": t.station_name, "lines": list(t.involved_lines)} for t in route.transfers
        ],
        "lines": list(route.lines),
        "segments": [
            {
                "line": s.line,
                "start_station": s.start_station,
                "end_station": s.end_station,
                "station_count": s.station_count,
                "distance_meters": s.distance,
            }
            for s in route.segments
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_path_report(route, query, fmt="text") -> PathReport:
    """Create a PathReport in the requested format ("text" or "json")."""
    if fmt == "text":
        content = format_text_report(route, query)
    elif fmt == "json":
        content = format_json_report(route, query)
    else:
        raise ValueError(f"unsupported output format '{fmt}'")
    return PathReport(format=fmt, content=content)
