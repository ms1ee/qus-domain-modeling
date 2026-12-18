"""Path query orchestration, visualization and export.

Builds a structured result for a query (station sequence, distance, fare,
transfers, estimated time), renders it as console text or JSON, and writes
reports to files.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time
from models import InputFormatError, PathNotFoundError, QueryLogicError, StationNotFoundError, SubwayError
from pathfinding import ShortestPath


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if meters < 1000:
        return f"{meters} m"
    return f"{meters / 1000:.2f} km ({meters} m)"


def _build_segments(names, edges):
    """Group consecutive edges that share a line into route segments.

    ``names`` and ``edges`` must be in travel order (start to end).
    """
    segments = []
    if not edges:
        return segments
    start = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[start].line:
            segments.append({
                "line": edges[start].line,
                "start": names[start],
                "end": names[i],
                "stations": names[start:i + 1],
                "distance_m": sum(e.distance for e in edges[start:i]),
            })
            start = i
    return segments


def _build_transfers(names, edges):
    """Return transfer details wherever the travelled line changes.

    ``names`` and ``edges`` must be in travel order (start to end).
    """
    transfers = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            transfers.append({
                "station": names[i + 1],
                "from_line": edges[i].line,
                "to_line": edges[i + 1].line,
            })
    return transfers


def run_query(network, start_query, end_query, config):
    """Run a complete fare and path query.

    Args:
        network: A ``SubwayNetwork`` instance.
        start_query: Starting station name as typed by the user.
        end_query: Ending station name as typed by the user.
        config: A ``PathfindingConfig`` instance.

    Returns:
        dict: Structured query result (see ``format_text_report`` and ``to_json_report``).

    Raises:
        StationNotFoundError: If a station cannot be resolved.
        QueryLogicError: If the start and end stations are identical.
        PathNotFoundError: If no path satisfies the constraints.
        SubwayError: If fare calculation fails.
    """
    notes = []
    try:
        start_name, start_exact = network.match_station(start_query)
    except StationNotFoundError as exc:
        raise StationNotFoundError(
            f"Starting station '{start_query}' does not exist, please check the station name"
        ) from exc
    try:
        end_name, end_exact = network.match_station(end_query)
    except StationNotFoundError as exc:
        raise StationNotFoundError(
            f"Ending station '{end_query}' does not exist, please check the station name"
        ) from exc

    if not start_exact:
        notes.append(f"Starting station '{start_query}' matched to nearest station '{start_name}'")
    if not end_exact:
        notes.append(f"Ending station '{end_query}' matched to nearest station '{end_name}'")

    if start_name == end_name:
        raise QueryLogicError("Starting station cannot be the same as the ending station")

    source = network.number_of(start_name)
    target = network.number_of(end_name)
    search = ShortestPath(network.graph, source, config)
    if not search.has_path_to(target):
        raise PathNotFoundError(
            f"No path found from '{start_name}' to '{end_name}' with the given constraints"
        )

    # path_with_edges backtracks from the target; reverse into travel order.
    back_nodes, back_edges = search.path_with_edges(target)
    nodes = list(reversed(back_nodes))
    edges = list(reversed(back_edges))
    names = [network.name_of(n) for n in nodes]
    distance_m = sum(e.distance for e in edges)
    transfers = search.get_transfer_count(target)

    try:
        fare = Sum_money(distance_m)
    except (TypeError, ValueError) as exc:
        raise SubwayError(f"Fare calculation failed: {exc}") from exc
    estimated = calculate_estimated_time(distance_m, transfers)

    segments = _build_segments(names, edges)
    transfer_details = _build_transfers(names, edges)
    lines_involved = []
    for segment in segments:
        if segment["line"] not in lines_involved:
            lines_involved.append(segment["line"])

    result = {
        "query": {
            "start": start_name,
            "end": end_name,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "notes": notes,
        "path": names,
        "distance": {
            "meters": distance_m,
            "kilometers": round(distance_m / 1000.0, 2),
            "display": format_distance(distance_m),
        },
        "fare": fare,
        "fare_text": f"Fare: {fare} yuan",
        "estimated_time_min": round(estimated, 1),
        "transfer_count": transfers,
        "lines": lines_involved,
        "segments": segments,
        "transfers": transfer_details,
    }
    result["summary"] = build_summary(result)
    return result


def build_summary(result):
    """Extract the key figures of a query result.

    The total distance is kept in meters only.
    """
    return {
        "total_distance_m": result["distance"]["meters"],
        "total_fare": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def format_text_report(result):
    """Render a query result as a human-readable console report."""
    query = result["query"]
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']} | Max transfers: "
               f"{query['max_transfers'] if query['max_transfers'] is not None else 'unlimited'} | "
               f"Line preference: {', '.join(query['line_preference']) or 'none'}")
    for note in result["notes"]:
        out.append(f"Note: {note}")
    out.append("-" * 60)
    out.append("Station sequence (end -> start):")
    out.append("  " + " -> ".join(reversed(result["path"])))
    out.append(f"Total distance: {result['distance']['display']}")
    out.append("Route segments:")
    for seg in result["segments"]:
        stops = len(seg["stations"]) - 1
        out.append(f"  [{seg['line']}] {seg['start']} -> {seg['end']} "
                   f"({stops} stops, {format_distance(seg['distance_m'])})")
    if result["transfers"]:
        out.append("Transfer stations:")
        for tr in result["transfers"]:
            out.append(f"  At {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Transfer count: {result['transfer_count']}")
    out.append(f"Lines involved: {', '.join(result['lines'])}")
    out.append(f"Estimated time: {result['estimated_time_min']:.1f} min")
    out.append(result["fare_text"])
    out.append("=" * 60)
    return "\n".join(out)


def to_json_report(result):
    """Render a query result as a JSON string for programmatic integration."""
    return json.dumps(result, ensure_ascii=False, indent=2)


def export_report(content, path, append=False):
    """Write report content to a UTF-8 file.

    Args:
        content: Text to write.
        path: Destination file path.
        append: If True, append to the file instead of overwriting it.
    """
    mode = "a" if append else "w"
    with open(path, mode, encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
