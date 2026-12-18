"""Path visualization, summary generation and report export (text / JSON)."""

import json


def _to_km(meters):
    """Convert meters to kilometers rounded to two decimals."""
    return round(meters / 1000.0, 2)


def build_segments(station_names, edges):
    """Group consecutive edges on the same line into line segments.

    Returns:
        list[dict]: Each dict has keys ``line``, ``from``, ``to``, ``stops``
        (number of stations travelled after boarding) and ``distance_m``.
    """
    segments = []
    if not edges:
        return segments

    def make(line, start_idx, end_idx, distance):
        return {
            "line": line,
            "from": station_names[start_idx],
            "to": station_names[end_idx],
            "stops": end_idx - start_idx,
            "distance_m": distance,
        }

    current_line = edges[0].line
    start_idx = 0
    distance = 0
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append(make(current_line, start_idx, i, distance))
            current_line = edge.line
            start_idx = i
            distance = 0
        distance += edge.weight
    segments.append(make(current_line, start_idx, len(edges), distance))
    return segments


def build_transfer_stations(station_names, edges, station_lines=None):
    """Identify the interchange stations where the riding line changes.

    Args:
        station_names: Station names along the path.
        edges: Edges along the path.
        station_lines: Optional callable ``name -> list of line names``.

    Returns:
        list[dict]: Each dict has keys ``station``, ``from_line``, ``to_line``
        and ``lines`` (all lines serving the station).
    """
    transfers = []
    for i in range(1, len(edges)):
        before, after = edges[i - 1].line, edges[i].line
        if before == after:
            continue
        name = station_names[i]
        lines = list(station_lines(name)) if station_lines else []
        for line in (before, after):
            if line not in lines:
                lines.append(line)
        transfers.append({
            "station": name,
            "from_line": before,
            "to_line": after,
            "lines": lines,
        })
    return transfers


def build_report(query, config, station_names, edges, total_distance,
                 fare, transfer_count, estimated_time, station_lines=None):
    """Assemble the full route report dictionary.

    Args:
        query: Tuple ``(start_name, end_name)``.
        config: PathfindingConfig used for the query.
        station_names: Ordered station names of the route.
        edges: Ordered Edge objects of the route.
        total_distance: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time: Estimated travel time in minutes.
        station_lines: Optional callable returning the lines of a station.

    Returns:
        dict: Report with query info, path, distance, fare, estimated time,
        transfer count, involved lines, segments and a summary.
    """
    line_names = []
    for edge in edges:
        if edge.line not in line_names:
            line_names.append(edge.line)
    segments = build_segments(station_names, edges)
    transfer_stations = build_transfer_stations(station_names, edges, station_lines)
    total_distance = round(total_distance, 2) if isinstance(total_distance, float) else total_distance
    distance_km = _to_km(total_distance)
    summary = {
        "total_distance_m": total_distance,
        "total_distance_km": distance_km,
        "fare": fare,
        "transfer_count": transfer_count,
        "estimated_time_min": estimated_time,
        "station_count": len(station_names),
    }
    return {
        "query": {
            "start": query[0],
            "end": query[1],
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(station_names),
        "distance_m": total_distance,
        "distance_km": distance_km,
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "lines": line_names,
        "segments": segments,
        "transfer_stations": transfer_stations,
        "summary": summary,
    }


def format_text(report):
    """Render a report as console-friendly text."""
    q = report["query"]
    path = report["path"]
    transfer_names = {t["station"] for t in report["transfer_stations"]}
    preference = ", ".join(q["line_preference"]) if q["line_preference"] else "none"
    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Fare Query Result")
    out.append("=" * 56)
    out.append(f"Starting station : {q['start']}")
    out.append(f"Ending station   : {q['end']}")
    out.append(f"Query mode       : {q['mode']}")
    out.append(f"Max transfers    : {q['max_transfers']}")
    out.append(f"Line preference  : {preference}")
    out.append("")
    out.append(f"Route ({len(path)} stations):")
    for i, name in enumerate(path, 1):
        mark = "  [transfer]" if name in transfer_names else ""
        out.append(f"  {i:>3}. {name}{mark}")
    out.append("")
    out.append("Line segments:")
    for seg in report["segments"]:
        out.append(f"  {seg['line']}: {seg['from']} -> {seg['to']} "
                   f"({seg['stops']} stops, {_to_km(seg['distance_m']):.2f} km)")
    out.append("")
    transfers = report["transfer_stations"]
    out.append(f"Transfer stations ({len(transfers)}):")
    if not transfers:
        out.append("  None (no transfer required)")
    for t in transfers:
        out.append(f"  - {t['station']}: {t['from_line']} -> {t['to_line']} "
                   f"(lines at station: {', '.join(t['lines'])})")
    out.append("")
    out.append(f"Lines involved   : {', '.join(report['lines'])}")
    out.append(f"Total distance   : {report['distance_m']} m "
               f"({report['distance_km']:.2f} km)")
    out.append(f"Transfers        : {report['transfer_count']}")
    out.append(f"Estimated time   : {report['estimated_time_min']:.1f} min")
    out.append("")
    out.append(f"Fare: {report['fare']} yuan")
    return "\n".join(out)


def format_json(report):
    """Render a report as an indented JSON string."""
    return json.dumps(report, ensure_ascii=False, indent=2)


def format_report(report, fmt="text"):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "text":
        return format_text(report)
    if fmt == "json":
        return format_json(report)
    raise ValueError(f"Unsupported output format '{fmt}'")
