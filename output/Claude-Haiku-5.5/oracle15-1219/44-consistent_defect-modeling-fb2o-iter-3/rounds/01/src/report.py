"""
Path visualization and export.

Builds a structured result dictionary for a route and renders it either as
console text or as JSON. Also provides the path summary and report export.
"""

import json


def format_distance(meters) -> str:
    """Show short distances in meters and long distances in kilometers (with meters)."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(total_distance_meters, total_fare_yuan, transfer_count, estimated_time_minutes) -> dict:
    """Return the path summary (PathSummary) as a dictionary."""
    return {
        "total_distance_meters": total_distance_meters,
        "total_fare_yuan": total_fare_yuan,
        "transfer_count": transfer_count,
        "estimated_time_minutes": round(estimated_time_minutes, 2),
    }


def build_route_details(network, nodes, edges) -> dict:
    """
    Derive line segments, transfer stations and involved lines of a route.

    Args:
        network: The ``Network`` the route belongs to.
        nodes: Station numbers from start to end.
        edges: Edges from start to end.

    Returns:
        Dictionary with ``station_sequence``, ``segments``, ``transfer_stations``
        and ``involved_lines`` (all in travel order).
    """
    names = [network.number_to_name[n] for n in nodes]

    segments = []
    index = 0
    while index < len(edges):
        line = edges[index].line
        end = index
        while end < len(edges) and edges[end].line == line:
            end += 1
        segments.append({
            "line": line,
            "from": names[index],
            "to": names[end],
            "stop_count": end - index,
        })
        index = end

    transfer_stations = []
    for position in range(1, len(edges)):
        if edges[position - 1].line != edges[position].line:
            station = names[position]
            lines = []
            candidates = [edges[position - 1].line, edges[position].line]
            candidates += network.graph.lines_of_station(station)
            for line in candidates:
                if line not in lines:
                    lines.append(line)
            transfer_stations.append({"station": station, "lines": lines})

    involved_lines = []
    for edge in edges:
        if edge.line not in involved_lines:
            involved_lines.append(edge.line)

    return {
        "station_sequence": names,
        "segments": segments,
        "transfer_stations": transfer_stations,
        "involved_lines": involved_lines,
    }


def build_result(network, start_name, end_name, config, nodes, edges,
                 transfers, fare, minutes, messages) -> dict:
    """
    Assemble the complete query result.

    The ``path`` field lists stations from the ending station to the starting
    station, as required by the PRD.
    """
    details = build_route_details(network, nodes, edges)
    total_distance = sum(edge.distance for edge in edges)
    if float(total_distance).is_integer():
        total_distance = int(total_distance)
    summary = build_summary(total_distance, fare, transfers, minutes)

    return {
        "query": {
            "start_station": start_name,
            "end_station": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(reversed(details["station_sequence"])),
        "station_count": len(details["station_sequence"]),
        "distance_display": format_distance(total_distance),
        "distance_km": round(total_distance / 1000.0, 3),
        "summary": summary,
        "involved_lines": details["involved_lines"],
        "line_segments": details["segments"],
        "transfer_stations": details["transfer_stations"],
        "messages": list(messages),
    }


def render_text(result: dict) -> str:
    """Render a query result as console-formatted text."""
    query = result["query"]
    summary = result["summary"]
    out = [
        "=" * 60,
        "Beijing Subway Fare Query Result",
        "=" * 60,
        f"Starting station : {query['start_station']}",
        f"Ending station   : {query['end_station']}",
        f"Query mode       : {query['mode']}",
    ]
    if query["max_transfers"] is not None:
        out.append(f"Max transfers    : {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference  : {', '.join(query['line_preference'])}")
    for message in result["messages"]:
        out.append(f"Note: {message}")

    out.append("")
    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(result["path"]))
    out.append(f"Stations passed  : {result['station_count']}")
    out.append(f"Total distance   : {result['distance_display']}")
    out.append(f"Transfers        : {summary['transfer_count']}")
    out.append(f"Estimated time   : {summary['estimated_time_minutes']:.1f} minutes")

    out.append("")
    out.append("Line segments (travel order):")
    for number, segment in enumerate(result["line_segments"], 1):
        out.append(f"  {number}. {segment['line']}: {segment['from']} -> {segment['to']} "
                   f"({segment['stop_count']} stop(s))")

    out.append("Transfer stations:")
    if result["transfer_stations"]:
        for transfer in result["transfer_stations"]:
            out.append(f"  - {transfer['station']}: {', '.join(transfer['lines'])}")
    else:
        out.append("  None")
    out.append(f"Involved lines: {', '.join(result['involved_lines'])}")

    out.append("")
    out.append(f"Fare: {summary['total_fare_yuan']} yuan")
    return "\n".join(out)


def render_json(result: dict) -> str:
    """Render a query result as indented JSON."""
    payload = {
        "query": result["query"],
        "path": result["path"],
        "station_count": result["station_count"],
        "distance": {
            "meters": result["summary"]["total_distance_meters"],
            "kilometers": result["distance_km"],
            "display": result["distance_display"],
        },
        "fare_yuan": result["summary"]["total_fare_yuan"],
        "estimated_time_minutes": result["summary"]["estimated_time_minutes"],
        "transfer_count": result["summary"]["transfer_count"],
        "involved_lines": result["involved_lines"],
        "line_segments": result["line_segments"],
        "transfer_stations": result["transfer_stations"],
        "messages": result["messages"],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_report(result: dict, fmt: str = "text", output_file=None) -> dict:
    """
    Render a result in the requested format and optionally append it to a file.

    Returns:
        Report dictionary with ``format``, ``content`` and ``output_file`` keys.

    Raises:
        ValueError: If the format is unknown.
        OSError: If the output file cannot be written.
    """
    if fmt == "json":
        content = render_json(result)
    elif fmt == "text":
        content = render_text(result)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")

    if output_file:
        with open(output_file, "a", encoding="utf-8") as handle:
            handle.write(content + "\n\n")

    return {"format": fmt, "content": content, "output_file": output_file}
