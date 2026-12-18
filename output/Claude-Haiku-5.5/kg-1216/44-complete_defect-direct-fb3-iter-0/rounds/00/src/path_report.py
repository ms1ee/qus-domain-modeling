"""Path visualization and export: summaries, console text and JSON reports."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters):
    """Format a distance using meters for short trips and kilometers for long ones."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_summary(network, source_name, target_name, shortest_path, config):
    """Build a structured summary of a computed route.

    Args:
        network: The ``SubwayNetwork`` the route was computed on.
        source_name: Official starting station name.
        target_name: Official ending station name.
        shortest_path: A ``ShortestPath`` computed from the starting station.
        config: The ``PathfindingConfig`` used for the query.

    Returns:
        A dictionary with query info, path, line segments, transfers, distance,
        fare, estimated time, transfer count and involved lines.
    """
    target_no = network.number_of(target_name)
    stations_no, edges = shortest_path.path_with_edges(target_no)
    names = [network.name_of(number) for number in stations_no]
    distance_m = shortest_path.dist_to.get(target_no, 0)
    transfer_count = shortest_path.get_transfer_count(target_no)

    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({"line": edge.line, "stations": [names[index]]})
        segments[-1]["stations"].append(names[index + 1])

    transfers = []
    for index in range(len(segments) - 1):
        transfers.append({
            "station": segments[index]["stations"][-1],
            "from_line": segments[index]["line"],
            "to_line": segments[index + 1]["line"],
        })

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    fare = Sum_money(distance_m)
    estimated_time = calculate_estimated_time(distance_m, transfer_count)

    return {
        "query": {
            "start": source_name,
            "end": target_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "segments": segments,
        "transfers": transfers,
        "lines": lines,
        "distance_m": distance_m,
        "distance_km": round(distance_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": round(estimated_time, 1),
        "transfer_count": transfer_count,
    }


def format_text(summary):
    """Render a summary as console-friendly text."""
    query = summary["query"]
    path = summary["path"]
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']}")
    out.append(f"Stations on route: {len(path)}")
    out.append("Station sequence:")
    out.append("  " + " -> ".join(path))
    out.append("Line segments:")
    for index, segment in enumerate(summary["segments"], 1):
        stations = segment["stations"]
        stops = len(stations) - 1
        out.append(f"  {index}. [{segment['line']}] {stations[0]} -> {stations[-1]} "
                   f"({stops} stop{'s' if stops != 1 else ''})")
    if summary["transfers"]:
        out.append("Transfer stations:")
        for transfer in summary["transfers"]:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> "
                       f"{transfer['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(summary['lines'])}")
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(summary):
    """Render a summary as an indented JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)
