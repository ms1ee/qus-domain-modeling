"""Path visualization and report generation (console text and JSON)."""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short distances, kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


def build_segments(network, stations, edges):
    """Group consecutive edges served by the same line into segments.

    Returns:
        list of dict: ``{"line": str, "stations": [names in travel order]}``.
    """
    if not edges:
        return []
    names = [network.name_of(number) for number in stations]
    segments = []
    current = {"line": edges[0].line, "stations": [names[0], names[1]]}
    for i in range(1, len(edges)):
        if edges[i].line == current["line"]:
            current["stations"].append(names[i + 1])
        else:
            segments.append(current)
            current = {"line": edges[i].line, "stations": [names[i], names[i + 1]]}
    segments.append(current)
    return segments


def build_transfers(network, stations, edges):
    """Return the transfer stations along a route.

    Returns:
        list of dict with keys station, from_line, to_line and lines (all lines
        serving the transfer station).
    """
    transfers = []
    for i in range(1, len(edges)):
        previous_line = edges[i - 1].line
        next_line = edges[i].line
        if previous_line != next_line:
            name = network.name_of(stations[i])
            transfers.append(
                {
                    "station": name,
                    "from_line": previous_line,
                    "to_line": next_line,
                    "lines": network.lines_of(name),
                }
            )
    return transfers


def lines_involved(edges):
    """Return the unique line names used by a route, in order of appearance."""
    result = []
    for edge in edges:
        if edge.line not in result:
            result.append(edge.line)
    return result


def build_summary(route, network):
    """Extract key information from a route.

    Returns:
        dict with distance_m, fare, transfer_count and estimated_time_min.
    """
    distance = route.distance
    transfers = route.transfers
    return {
        "distance_m": distance,
        "fare": Sum_money(distance),
        "transfer_count": transfers,
        "estimated_time_min": calculate_estimated_time(distance, transfers),
    }


def render_text(route, network, query_info):
    """Render a human-readable console report.

    Args:
        route: A ``RouteResult``.
        network: The ``SubwayNetwork`` used for name lookups.
        query_info: dict with start, end, mode, max_transfers, line_preference.
    """
    summary = build_summary(route, network)
    names = [network.name_of(number) for number in route.stations]
    segments = build_segments(network, route.stations, route.edges)
    transfers = build_transfers(network, route.stations, route.edges)
    involved = lines_involved(route.edges)

    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("=" * 60)
    out.append(f"From: {query_info['start']}    To: {query_info['end']}")
    out.append(f"Mode: {query_info['mode']}")
    if query_info.get("max_transfers") is not None:
        out.append(f"Max transfers: {query_info['max_transfers']}")
    if query_info.get("line_preference"):
        out.append("Line preference: " + ", ".join(query_info["line_preference"]))
    out.append("")
    out.append("Station sequence (from end to start): " + " -> ".join(reversed(names)))
    out.append("")
    out.append(f"Total distance: {format_distance(summary['distance_m'])}")
    out.append(f"Transfers: {summary['transfer_count']}")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} minutes")
    out.append("")
    out.append("Route segments:")
    for segment in segments:
        out.append(f"  [{segment['line']}] " + " -> ".join(segment["stations"]))
    out.append("")
    if transfers:
        out.append("Transfer stations:")
        for transfer in transfers:
            out.append(
                f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
                f" (lines at this station: {', '.join(transfer['lines'])})"
            )
    else:
        out.append("Transfer stations: none")
    out.append("Lines involved: " + ", ".join(involved))
    out.append("")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def render_json(route, network, query_info):
    """Render the route as a JSON document for programmatic use."""
    summary = build_summary(route, network)
    document = {
        "query": {
            "start": query_info["start"],
            "end": query_info["end"],
            "mode": query_info["mode"],
            "max_transfers": query_info.get("max_transfers"),
            "line_preference": list(query_info.get("line_preference") or []),
        },
        "path": [network.name_of(number) for number in route.stations],
        "segments": build_segments(network, route.stations, route.edges),
        "distance_m": summary["distance_m"],
        "distance_km": round(summary["distance_m"] / 1000.0, 3),
        "fare": summary["fare"],
        "estimated_time_min": round(summary["estimated_time_min"], 2),
        "transfer_count": summary["transfer_count"],
        "transfers": build_transfers(network, route.stations, route.edges),
        "lines": lines_involved(route.edges),
    }
    return json.dumps(document, ensure_ascii=False, indent=2)
