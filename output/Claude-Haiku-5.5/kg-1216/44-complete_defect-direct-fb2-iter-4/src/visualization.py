"""Path visualization, summary generation and report export."""

import json

from fare_calculator import Sum_money, calculate_estimated_time, format_fare


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long trips."""
    if meters < 1000:
        return f"{meters} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(route):
    """Extract the key figures of a route.

    Returns:
        dict with distance_m, distance_km, fare, transfer_count,
        estimated_time_min and lines.
    """
    fare = Sum_money(route.distance_m)
    minutes = calculate_estimated_time(route.distance_m, route.transfer_count)
    return {
        "distance_m": route.distance_m,
        "distance_km": round(route.distance_m / 1000.0, 2),
        "fare": fare,
        "transfer_count": route.transfer_count,
        "estimated_time_min": round(minutes, 1),
        "lines": list(route.lines),
    }


def build_record(query, route):
    """Combine query information, route and summary into one record."""
    return {
        "query": dict(query),
        "route": route,
        "summary": build_summary(route),
    }


def format_text(record):
    """Render a record as console-friendly text."""
    query = record["query"]
    route = record["route"]
    summary = record["summary"]
    preferred = query.get("line_preference") or "none"
    max_t = query.get("max_transfers")
    max_t_text = "unlimited" if max_t is None else str(max_t)

    out = []
    out.append("=" * 60)
    out.append(f"Query: {route.start} -> {route.end}")
    out.append(f"Mode: {query['mode']} | Max transfers: {max_t_text} | Line preference: {preferred}")
    out.append("-" * 60)
    out.append("Route segments:")
    for index, segment in enumerate(route.segments, 1):
        out.append(f"  [{index}] {segment['line']}: {' -> '.join(segment['stations'])}")
    if route.transfers:
        out.append("Transfer stations:")
        for item in route.transfers:
            out.append(f"  - {item['station']}: {item['from_line']} -> {item['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Complete station sequence ({len(route.stations)} stations):")
    out.append("  " + ", ".join(route.stations))
    out.append(f"Total distance: {format_distance(route.distance_m)}")
    out.append(f"Transfers: {route.transfer_count}")
    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(format_fare(summary["fare"]))
    out.append("=" * 60)
    return "\n".join(out)


def build_report_dict(record):
    """Convert a record into a JSON-serialisable dictionary."""
    query = record["query"]
    route = record["route"]
    summary = record["summary"]
    return {
        "query": {
            "start": route.start,
            "end": route.end,
            "mode": query["mode"],
            "max_transfers": query.get("max_transfers"),
            "line_preference": query.get("line_preference"),
        },
        "path": list(route.stations),
        "distance": {
            "meters": route.distance_m,
            "kilometers": summary["distance_km"],
        },
        "fare": summary["fare"],
        "estimated_time_min": summary["estimated_time_min"],
        "transfer_count": route.transfer_count,
        "transfers": [dict(t) for t in route.transfers],
        "lines": list(route.lines),
        "segments": [
            {"line": seg["line"], "stations": list(seg["stations"])}
            for seg in route.segments
        ],
    }


def format_json(record):
    """Render a record as a JSON string."""
    return json.dumps(build_report_dict(record), ensure_ascii=False, indent=2)


def export_records(records, path, fmt):
    """Write all records to a file in the requested format ('text' or 'json').

    The file is overwritten each time so that it always reflects the full
    session results.
    """
    if fmt == "json":
        content = json.dumps(
            [build_report_dict(r) for r in records], ensure_ascii=False, indent=2
        )
    else:
        content = "\n\n".join(format_text(r) for r in records) + "\n"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
