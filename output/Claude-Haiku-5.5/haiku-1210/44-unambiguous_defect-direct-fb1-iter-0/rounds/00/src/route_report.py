"""Path visualisation, summaries and report export."""

import json

from route_planner import RouteResult

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def build_summary(result: RouteResult) -> dict:
    """Extract the key figures of a route."""
    return {
        "total_distance_km": result.total_distance_km,
        "total_distance_m": result.total_distance_m,
        "fare": result.fare,
        "transfers": result.transfer_count,
        "estimated_time_min": result.estimated_time_min,
    }


def result_to_dict(result: RouteResult) -> dict:
    """Convert a route result into a JSON-serialisable dictionary."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.preferred_lines),
        },
        "path": {
            "stations": list(result.stations),
            "station_count": len(result.stations),
        },
        "segments": [
            {
                "line": seg.line,
                "stations": list(seg.stations),
                "distance_m": seg.distance_m,
            }
            for seg in result.segments
        ],
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "distance": {
            "meters": result.total_distance_m,
            "kilometers": result.total_distance_km,
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "involved_lines": list(result.involved_lines),
    }


def format_text(result: RouteResult) -> str:
    """Render a route result as console-friendly text."""
    bar = "=" * 60
    thin = "-" * 60
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    pref = ", ".join(result.preferred_lines) if result.preferred_lines else "none"
    lines = [
        bar,
        f"Route query: {result.start} -> {result.end}",
        f"Mode: {MODE_LABELS.get(result.mode, result.mode)} | "
        f"Max transfers: {max_t} | Line preference: {pref}",
        thin,
        "Line segments:",
    ]
    for index, segment in enumerate(result.segments, 1):
        lines.append(
            f"  [{index}] {segment.line}: {' -> '.join(segment.stations)} "
            f"({len(segment.stations)} stations, {segment.distance_m} m)"
        )
    if result.transfers:
        lines.append("Transfer stations:")
        for transfer in result.transfers:
            lines.append(
                f"  * {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("Transfer stations: none")
    lines.append(f"Complete station sequence ({len(result.stations)} stations):")
    lines.append("  " + " -> ".join(result.stations))
    lines.append(thin)
    lines.append(
        f"Total distance: {result.total_distance_m} m ({result.total_distance_km:.2f} km)"
    )
    lines.append(f"Transfers: {result.transfer_count}")
    lines.append(f"Lines involved: {', '.join(result.involved_lines)}")
    lines.append(f"Estimated travel time: {result.estimated_time_min:.1f} minutes")
    lines.append(f"Fare: {result.fare} yuan")
    lines.append(bar)
    return "\n".join(lines)


def format_json(result: RouteResult) -> str:
    """Render a route result as indented JSON."""
    return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)


def render(result: RouteResult, fmt: str) -> str:
    """Render using the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(result)
    return format_text(result)


def render_collection(results, fmt: str) -> str:
    """Render several results for file export (JSON array or concatenated text)."""
    if fmt == "json":
        return json.dumps([result_to_dict(r) for r in results], ensure_ascii=False, indent=2) + "\n"
    return "\n\n".join(format_text(r) for r in results) + "\n"
