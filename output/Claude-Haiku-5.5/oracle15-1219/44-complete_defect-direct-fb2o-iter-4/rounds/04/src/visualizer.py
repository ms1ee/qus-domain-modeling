"""Path visualization and export: console text reports, JSON reports and summaries."""


def format_distance(meters):
    """Format a distance showing both meters and kilometers.

    Short distances (under 1 km) lead with meters; long distances lead with kilometers.
    """
    km = meters / 1000
    if meters < 1000:
        return f"{meters} m ({km:.2f} km)"
    return f"{km:.2f} km ({meters} m)"


def summary(result):
    """Return the key summary figures of a route result."""
    return {
        "total_distance_km": round(result.distance_m / 1000, 2),
        "total_fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time,
    }


def text_report(result):
    """Build the console-formatted text report for a route result."""
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    preference = ", ".join(result.preferred_lines) or "none"
    divider = "=" * 60
    out = [
        divider,
        f"Route query: {result.start} -> {result.end}",
        f"Mode: {result.mode}",
        f"Max transfers: {max_t}    Line preference: {preference}",
        "-" * 60,
        f"Station sequence ({len(result.station_names)} stations):",
        "  " + " -> ".join(result.station_names),
        "",
        "Line segments:",
    ]
    for segment in result.segments:
        out.append(f"  [{segment['line']}] " + " -> ".join(segment["stations"]))
    out.append("")

    if result.transfers:
        out.append("Transfer stations:")
        for item in result.transfers:
            out.append(f"  {item['station']}: {item['from_line']} -> {item['to_line']}")
    else:
        out.append("Transfer stations: none")

    out.extend([
        f"Number of transfers: {result.transfer_count}",
        f"Lines involved: {', '.join(result.lines)}",
        f"Total distance: {format_distance(result.distance_m)}",
        f"Estimated time: {result.estimated_time:.2f} minutes",
        f"Fare: {result.fare} yuan",
        divider,
    ])
    return "\n".join(out)


def json_report(result):
    """Build a JSON-serializable dictionary describing a route result."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.preferred_lines,
        },
        "path": list(result.station_names),
        "distance": {
            "meters": result.distance_m,
            "kilometers": round(result.distance_m / 1000, 2),
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": [dict(item) for item in result.transfers],
        "lines": result.lines,
        "segments": [
            {"line": seg["line"], "stations": list(seg["stations"])}
            for seg in result.segments
        ],
        "summary": summary(result),
    }
