"""Report generation: console text, JSON and summary extraction."""

import json

from query import QueryResult  # noqa: F401  (documents the expected input type)


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers otherwise."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def build_summary(result):
    """Extract key figures of a query result into a dictionary."""
    return {
        "total_distance_m": result.distance,
        "total_distance_km": round(result.distance / 1000.0, 3),
        "fare": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time,
        "lines": list(result.lines),
    }


def format_text(result):
    """Render a QueryResult as human-readable console text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Starting station : {result.start}")
    out.append(f"Ending station   : {result.end}")
    out.append(f"Mode             : {result.mode}")
    max_t = "unlimited" if result.max_transfers is None else str(result.max_transfers)
    out.append(f"Max transfers    : {max_t}")
    prefs = ", ".join(result.line_preference) or "none"
    out.append(f"Line preference  : {prefs}")

    if not result.found:
        out.append("")
        out.append(f"No route found: {result.message}")
        return "\n".join(out)

    out.append("")
    out.append(f"Route ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, 1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("Line segments:")
    for seg in result.segments:
        out.append(f"  [{seg.line}] {seg.start} -> {seg.end} "
                   f"({seg.hops} stop(s), {format_distance(seg.distance)})")

    out.append("")
    if result.transfers:
        out.append(f"Transfer stations ({len(result.transfers)}):")
        for transfer in result.transfers:
            out.append(f"  - {transfer.station}: {transfer.from_line} -> {transfer.to_line}")
    else:
        out.append("Transfer stations: none")

    out.append("")
    out.append("Summary:")
    out.append(f"  Total distance : {format_distance(result.distance)}")
    out.append(f"  Transfers      : {result.transfer_count}")
    out.append(f"  Estimated time : {result.estimated_time:.1f} min")
    out.append(f"  Lines involved : {', '.join(result.lines)}")
    out.append("")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def format_json(result):
    """Render a QueryResult as a JSON document for programmatic use."""
    payload = {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "found": result.found,
        "message": result.message,
        "path": result.stations,
        "distance": {
            "meters": result.distance,
            "kilometers": round(result.distance / 1000.0, 3),
        },
        "fare": result.fare,
        "estimated_time_minutes": result.estimated_time,
        "transfer_count": result.transfer_count,
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in result.transfers
        ],
        "lines": result.lines,
        "segments": [
            {"line": s.line, "start": s.start, "end": s.end,
             "hops": s.hops, "distance_m": s.distance}
            for s in result.segments
        ],
        "summary": build_summary(result) if result.found else None,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_report(result, output_format="text"):
    """Render a QueryResult in the requested format ('text' or 'json')."""
    if output_format == "json":
        return format_json(result)
    return format_text(result)
