"""Path visualization and export.

Builds structured route summaries and renders them either as console text or
as JSON, and writes query results to files.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


REPORT_FORMATS = ("text", "json")


def format_distance(meters):
    """Format a distance: meters for short distances, meters and kilometers otherwise."""
    meters = int(round(meters))
    if meters < 1000:
        return f"{meters} m"
    return f"{meters} m ({meters / 1000:.2f} km)"


def build_route_summary(network, route, config, start_name, end_name):
    """Build a structured summary of a route.

    The ``path`` field lists the station sequence from the ending station back
    to the starting station, as required by the path report specification.

    Returns:
        dict: Summary with query information, path, distance, fare, estimated
        time, transfer count, transfers, involved lines and segments.
    """
    number_to_name = network.number_to_name
    travel_names = [number_to_name[number] for number in route.stations]

    transfers = []
    for index, segment in enumerate(route.segments[:-1]):
        following = route.segments[index + 1]
        transfers.append(
            {
                "station": number_to_name[segment.end],
                "from_line": segment.line,
                "to_line": following.line,
            }
        )

    segments = []
    for segment in route.segments:
        segments.append(
            {
                "line": segment.line,
                "from": number_to_name[segment.start],
                "to": number_to_name[segment.end],
                "distance_m": segment.distance,
                "stations": [number_to_name[number] for number in segment.stations],
            }
        )

    fare = Sum_money(route.distance)
    estimated_time = round(calculate_estimated_time(route.distance, route.transfer_count), 1)

    return {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines) if config.preferred_lines else None,
        },
        "path": list(reversed(travel_names)),
        "distance_m": route.distance,
        "distance_display": format_distance(route.distance),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": route.transfer_count,
        "transfers": transfers,
        "lines": route.lines,
        "segments": segments,
    }


def format_text(summary):
    """Render a route summary as human-readable console text."""
    query = summary["query"]
    rule = "=" * 60
    max_transfers = query["max_transfers"] if query["max_transfers"] is not None else "unlimited"
    preference = ", ".join(query["line_preference"]) if query["line_preference"] else "none"

    out = [
        rule,
        "Beijing Subway Fare Query Result",
        rule,
        f"Starting station : {query['start']}",
        f"Ending station   : {query['end']}",
        f"Path mode        : {query['mode']}",
        f"Max transfers    : {max_transfers}",
        f"Line preference  : {preference}",
        "",
        "Station sequence (end -> start):",
    ]
    for index, name in enumerate(summary["path"], start=1):
        out.append(f"  {index:>3}. {name}")

    out.extend(
        [
            "",
            f"Total distance   : {summary['distance_display']}",
            f"Estimated time   : {summary['estimated_time_min']:.1f} min",
            f"Transfers        : {summary['transfer_count']}",
            f"Lines involved   : {', '.join(summary['lines'])}",
            "",
            "Route segments (travel order):",
        ]
    )
    for segment in summary["segments"]:
        out.append(
            f"  {segment['line']}: {' -> '.join(segment['stations'])} "
            f"({format_distance(segment['distance_m'])})"
        )

    out.append("")
    out.append("Transfer stations:")
    if summary["transfers"]:
        for transfer in summary["transfers"]:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("  None (no transfer required)")

    out.extend(["", f"Fare: {summary['fare']} yuan", rule])
    return "\n".join(out)


def format_json(summary):
    """Render a route summary as a JSON string."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def render_result(summary, fmt):
    """Render a summary in the requested format (``text`` or ``json``)."""
    if fmt == "json":
        return format_json(summary)
    if fmt == "text":
        return format_text(summary)
    raise ValueError(f"Unsupported output format: {fmt}")


def export_results(summaries, output_file, fmt):
    """Write all query results to ``output_file``.

    Text results are separated by blank lines. JSON results are written as a
    JSON array of query summaries.

    Raises:
        ValueError: If the format is unsupported.
        OSError: If the file cannot be written.
    """
    if fmt == "json":
        content = json.dumps(summaries, ensure_ascii=False, indent=2) + "\n"
    elif fmt == "text":
        content = "\n\n".join(format_text(summary) for summary in summaries) + "\n"
    else:
        raise ValueError(f"Unsupported output format: {fmt}")
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(content)
