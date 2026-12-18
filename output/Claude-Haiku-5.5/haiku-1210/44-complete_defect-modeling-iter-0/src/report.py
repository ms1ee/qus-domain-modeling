"""Path visualisation and report export in text and JSON formats."""

import json

from models import Query, Route, Summary  # noqa: F401  (for type reference)


def format_distance(meters):
    """Format a distance: meters for short trips, kilometres for long ones.

    Both units are shown; the primary unit depends on the distance.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def line_segments(route):
    """Group consecutive edges served by the same line.

    Returns:
        list[tuple]: ``(line, first_station, last_station, edge_count)`` entries.
    """
    segments = []
    if not route.edges:
        return segments
    start_idx = 0
    for i, edge in enumerate(route.edges):
        is_last = i == len(route.edges) - 1
        if is_last or route.edges[i + 1].line != edge.line:
            segments.append(
                (edge.line, route.station_sequence[start_idx], route.station_sequence[i + 1], i - start_idx + 1)
            )
            start_idx = i + 1
    return segments


def format_text(query, route, summary):
    """Render a console-friendly report.

    Args:
        query: The ``Query`` that produced the route.
        route: The ``Route``.
        summary: The ``Summary`` of the route.

    Returns:
        str: Multi-line report text.
    """
    rule = "-" * 60
    heavy = "=" * 60
    transfer_names = {t.station for t in route.transfers}

    out = [
        heavy,
        "Beijing Subway Fare Report",
        heavy,
        f"Start station : {query.start_station}",
        f"End station   : {query.end_station}",
        f"Query mode    : {query.mode}",
        f"Max transfers : {_optional(query.max_transfers)}",
        f"Line pref.    : {_optional(query.line_preference)}",
        rule,
        f"Station sequence ({len(route.station_sequence)} stations):",
    ]
    for idx, name in enumerate(route.station_sequence, start=1):
        marker = "  [transfer station]" if name in transfer_names else ""
        out.append(f"  {idx:>3}. {name}{marker}")

    out.append(rule)
    out.append("Line segments:")
    segments = line_segments(route)
    if segments:
        for line, first, last, stops in segments:
            out.append(f"  {line}: {first} -> {last} ({stops} segment(s))")
    else:
        out.append("  (no travel segments)")

    out.append(rule)
    out.append("Transfers:")
    if route.transfers:
        for t in route.transfers:
            out.append(f"  - At {t.station}: {t.from_line} -> {t.to_line}")
    else:
        out.append("  None (no transfer required)")
    out.append(f"Lines involved: {', '.join(route.involved_lines) or 'N/A'}")

    out.append(rule)
    out.append(f"Total distance : {format_distance(route.total_distance_meters)}")
    out.append(f"Transfer count : {summary.transfer_count}")
    out.append(f"Estimated time : {summary.estimated_time_minutes:.1f} min")
    out.append(f"Fare: {summary.total_fare} yuan")
    out.append(heavy)
    return "\n".join(out)


def format_json(query, route, summary, indent=2):
    """Render a structured JSON report.

    Args:
        query: The ``Query``.
        route: The ``Route``.
        summary: The ``Summary``.
        indent: JSON indentation, or None for a single compact line.

    Returns:
        str: JSON text.
    """
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 2),
        "distance_km": summary.total_distance_km,
        "fare": summary.total_fare,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "involved_lines": list(route.involved_lines),
        "transfers": [
            {"station": t.station, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "line_segments": [
            {"line": line, "from": first, "to": last, "edges": count}
            for line, first, last, count in line_segments(route)
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=indent)


def write_report(content, output_file, append=False):
    """Write report content to a file.

    Args:
        content: Text to write.
        output_file: Destination path.
        append: If True, append to the file instead of overwriting it.

    Raises:
        OSError: If the file cannot be written.
    """
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as fh:
        fh.write(content)


def _optional(value):
    """Display helper for optional values."""
    return "none" if value is None else str(value)
