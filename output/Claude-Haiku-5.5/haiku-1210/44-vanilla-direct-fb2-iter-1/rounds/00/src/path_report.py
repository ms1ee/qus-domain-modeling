"""Path visualization, summary generation and report export."""
import json

from route_service import RouteResult

SEPARATOR = "=" * 60
SUB_SEPARATOR = "-" * 60


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones.

    Short distances (< 1000 m) are shown as '850 m (0.85 km)'; longer distances as
    '12.50 km (12500 m)'.
    """
    km = meters / 1000.0
    if meters < 1000:
        return f"{meters:.0f} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters:.0f} m)"


def build_summary(result: RouteResult) -> dict:
    """Extract key figures of a route: distance, fare, transfers and estimated time."""
    return {
        "total_distance_m": round(result.total_distance, 2),
        "total_distance_km": round(result.total_distance / 1000.0, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_min": round(result.estimated_time, 1),
    }


def to_dict(result: RouteResult) -> dict:
    """Build the structured (JSON-serialisable) representation of a route."""
    summary = build_summary(result)
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": list(result.station_names),
        "distance_m": summary["total_distance_m"],
        "distance_km": summary["total_distance_km"],
        "fare": result.fare,
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": result.transfer_count,
        "transfer_stations": [dict(item) for item in result.transfer_details],
        "lines": list(result.lines),
        "segments": [
            {
                "line": seg["line"],
                "from": seg["from"],
                "to": seg["to"],
                "stations": list(seg["stations"]),
                "distance_m": seg["distance_m"],
            }
            for seg in result.segments
        ],
    }


def to_json(result: RouteResult) -> str:
    """Render the route as indented JSON text."""
    return json.dumps(to_dict(result), ensure_ascii=False, indent=2)


def to_text(result: RouteResult) -> str:
    """Render the route as a human-readable console report."""
    out = []
    out.append(SEPARATOR)
    out.append("Beijing Subway Fare Query Result")
    out.append(SEPARATOR)
    out.append(f"Starting station : {result.start}")
    out.append(f"Ending station   : {result.end}")
    out.append(f"Query mode       : {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers    : {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference  : {', '.join(result.line_preference)}")
    out.append("")

    out.append(f"Station sequence ({len(result.station_names)} stations):")
    for index, name in enumerate(result.station_names, 1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    if not result.segments:
        out.append("  (start and end are the same station)")
    for seg in result.segments:
        stops = len(seg["stations"]) - 1
        out.append(
            f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
            f"({stops} stop(s), {format_distance(seg['distance_m'])})"
        )
    out.append("")

    out.append(f"Total distance   : {format_distance(result.total_distance)}")
    out.append(f"Transfers        : {result.transfer_count}")
    if result.transfer_details:
        out.append("Transfer stations:")
        for item in result.transfer_details:
            out.append(f"  - {item['station']}: {item['from_line']} -> {item['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved   : {', '.join(result.lines) if result.lines else 'none'}")
    out.append(f"Estimated time   : {result.estimated_time:.1f} min")
    out.append(SUB_SEPARATOR)
    out.append(f"Fare: {result.fare} yuan")
    out.append(SEPARATOR)
    return "\n".join(out)


def format_result(result: RouteResult, output_format="text") -> str:
    """Render the route in the requested format ('text' or 'json')."""
    if output_format == "json":
        return to_json(result)
    if output_format == "text":
        return to_text(result)
    raise ValueError(f"Unsupported output format '{output_format}'")


def export_report(content, output_file):
    """Append a rendered report to a file (creates the file if needed)."""
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n\n")
