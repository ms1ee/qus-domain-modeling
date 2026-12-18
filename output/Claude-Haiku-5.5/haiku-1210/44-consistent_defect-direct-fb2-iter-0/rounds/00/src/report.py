"""Path visualization and report generation (console text and JSON)."""

import json


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract the key path summary values from a QueryResult."""
    return {
        "total_distance_m": result.distance_m,
        "fare_yuan": result.fare,
        "transfer_count": result.transfers,
        "estimated_time_min": round(result.estimated_minutes, 1),
    }


def format_text(result):
    """Render a QueryResult as human-readable console text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Start: {result.origin}")
    out.append(f"End: {result.destination}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.preferred_lines:
        out.append(f"Preferred lines: {', '.join(result.preferred_lines)}")
    for note in result.notes:
        out.append(f"Note: {note}")
    out.append("")

    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(reversed(result.stations)))
    out.append("")

    out.append("Route segments:")
    for index, segment in enumerate(result.segments, start=1):
        out.append(f"  [{index}] {segment['line']}: " + " -> ".join(segment["stations"]))
    out.append("")

    if result.transfer_details:
        out.append("Transfer stations:")
        for transfer in result.transfer_details:
            out.append(
                f"  At {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")

    out.append(f"Total distance: {format_distance(result.distance_m)}")
    out.append(f"Transfers: {result.transfers}")
    out.append(f"Estimated time: {result.estimated_minutes:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def format_json(result):
    """Render a QueryResult as a structured JSON document."""
    payload = {
        "query": {
            "origin_input": result.origin_input,
            "destination_input": result.destination_input,
            "origin": result.origin,
            "destination": result.destination,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": {
            "stations_start_to_end": result.stations,
            "segments": result.segments,
            "transfer_stations": result.transfer_details,
        },
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000.0, 2),
        },
        "fare": {
            "yuan": result.fare,
            "display": f"Fare: {result.fare} yuan",
        },
        "estimated_time_minutes": round(result.estimated_minutes, 1),
        "transfer_count": result.transfers,
        "lines": result.lines,
        "summary": build_summary(result),
        "notes": result.notes,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
