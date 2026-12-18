"""Path visualisation and export (console text and JSON reports)."""
import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short distances, kilometres for long ones."""
    value = int(round(meters))
    if value < 1000:
        return f"{value} m"
    return f"{value / 1000:.2f} km ({value} m)"


def _build_segments(names, edges):
    """Group consecutive edges that share a line into segments.

    Each segment is {"line": str, "stations": [names]} where the stations run
    from the segment's first station to its last station.
    """
    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        last = index
        while last + 1 < len(edges) and edges[last + 1].line == line:
            last += 1
        segments.append({"line": line, "stations": names[index:last + 2]})
        index = last + 1
    return segments


def make_report_data(query, graph, result):
    """Build the structured report data shared by the text and JSON renderers.

    query: dict with start, end, mode, max_transfers, line_preference.
    result: PathResult from the pathfinding module.
    """
    names = [graph.name_of(number) for number in result.station_numbers]
    segments = _build_segments(names, result.edges)

    transfers = []
    for index in range(1, len(segments)):
        previous, current = segments[index - 1], segments[index]
        transfers.append({
            "station": previous["stations"][-1],
            "from_line": previous["line"],
            "to_line": current["line"],
        })

    distance_m = int(round(result.distance))
    fare = Sum_money(distance_m)
    minutes = round(calculate_estimated_time(distance_m, result.transfer_count), 1)

    return {
        "query": dict(query),
        "path": names,
        "segments": segments,
        "transfers": transfers,
        "lines": result.lines(),
        "distance": distance_m,
        "distance_display": format_distance(distance_m),
        "fare": fare,
        "estimated_time_min": minutes,
        "transfer_count": result.transfer_count,
        "summary": {
            "total_distance_m": distance_m,
            "total_fare": fare,
            "transfer_count": result.transfer_count,
            "estimated_time_min": minutes,
        },
    }


def render_text_report(data):
    """Render the console-formatted text report."""
    query = data["query"]
    lines = []
    lines.append("=" * 50)
    lines.append("Beijing Subway Route")
    lines.append("=" * 50)
    lines.append(f"From: {query['start']}")
    lines.append(f"To:   {query['end']}")
    lines.append(f"Mode: {query['mode']}")
    lines.append(f"Total distance: {data['distance_display']}")
    lines.append(f"Transfers: {data['transfer_count']}")
    lines.append(f"Estimated time: {data['estimated_time_min']:.1f} min")
    lines.append(f"Fare: {data['fare']} yuan")
    lines.append("")
    reversed_path = list(reversed(data["path"]))
    lines.append("Station sequence (end -> start):")
    lines.append("  " + " -> ".join(reversed_path))
    lines.append("")
    lines.append("Line segments:")
    for segment in data["segments"]:
        stops = segment["stations"]
        lines.append(f"  [{segment['line']}] {' -> '.join(stops)} ({len(stops) - 1} stop(s))")
    lines.append("")
    lines.append("Transfer stations:")
    if data["transfers"]:
        for transfer in data["transfers"]:
            lines.append(f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        lines.append("  None (direct journey)")
    lines.append("")
    lines.append(f"Lines involved: {', '.join(data['lines']) if data['lines'] else 'None'}")
    return "\n".join(lines)


def render_json_report(data, indent=2):
    """Render the structured JSON report."""
    return json.dumps(data, ensure_ascii=False, indent=indent)


def write_report(data, fmt, output_file):
    """Append a report to output_file.

    Text reports are appended as blocks separated by a rule line; JSON reports
    are appended as one compact JSON object per line (JSON Lines).
    """
    if fmt == "json":
        content = json.dumps(data, ensure_ascii=False) + "\n"
    else:
        content = render_text_report(data) + "\n" + "-" * 50 + "\n"
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(content)
