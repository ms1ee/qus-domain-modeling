"""Path visualization and report export.

Builds a structured route description (stations, distance, fare, transfers,
lines, estimated time) and renders it as console text or JSON.

Input station/edge sequences are in backtracking order (end to start), as
returned by ``ShortestPath.path_with_edges``.
"""

import json

try:
    from .fare_calculator import Sum_money, calculate_estimated_time
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if distance_m < 1000:
        return f"{distance_m} m"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def _segment_route(names, edges):
    """Split a route into same-line segments and list the transfer points.

    Args:
        names: Station names from start to end.
        edges: Edge objects along the route, from start to end.

    Returns:
        tuple: ``(segments, transfers)`` where segments are dicts with keys
        ``line``, ``from``, ``to``, ``stations`` and transfers are dicts with
        keys ``station``, ``from_line``, ``to_line``.
    """
    if not edges:
        return [], []

    segments = []
    transfers = []
    seg_line = edges[0].line
    seg_start = 0
    for idx, edge in enumerate(edges):
        if edge.line != seg_line:
            transfers.append(
                {"station": names[idx], "from_line": seg_line, "to_line": edge.line}
            )
            segments.append(
                {
                    "line": seg_line,
                    "from": names[seg_start],
                    "to": names[idx],
                    "stations": idx - seg_start + 1,
                }
            )
            seg_line = edge.line
            seg_start = idx
    segments.append(
        {
            "line": seg_line,
            "from": names[seg_start],
            "to": names[-1],
            "stations": len(names) - 1 - seg_start + 1,
        }
    )
    return segments, transfers


def build_route_info(network, start_name, end_name, mode, station_numbers, edges):
    """Create the structured route information for a query result.

    Args:
        network: SubwayNetwork used to translate station numbers into names.
        start_name: Official starting station name.
        end_name: Official ending station name.
        mode: Path query mode used.
        station_numbers: Station numbers in backtracking order (end to start).
        edges: Edge objects in backtracking order (end to start).

    Returns:
        dict: Route information including fare and estimated time. The
        ``path`` field is ordered from end to start.
    """
    if not station_numbers:
        raise ValueError("Route contains no stations")

    # Restore travel order (start -> end) for segmentation and totals.
    travel_numbers = list(reversed(station_numbers))
    travel_edges = list(reversed(edges))

    names = [network.name_of(number) for number in travel_numbers]
    total_m = int(sum(edge.distance for edge in travel_edges))
    segments, transfers = _segment_route(names, travel_edges)

    lines_involved = []
    for edge in travel_edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)

    transfer_count = len(transfers)
    fare = Sum_money(total_m)
    estimated_time = round(calculate_estimated_time(total_m, transfer_count), 2)

    return {
        "query": {"start": start_name, "end": end_name, "mode": mode},
        "path": list(reversed(names)),
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 3),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "lines": lines_involved,
        "transfer_stations": transfers,
        "segments": segments,
        "summary": {
            "distance_m": total_m,
            "fare": fare,
            "transfer_count": transfer_count,
            "estimated_time_min": estimated_time,
        },
    }


def format_text(info):
    """Render route information as console-formatted text."""
    query = info["query"]
    out = []
    out.append("=" * 56)
    out.append("Beijing Subway Route Report")
    out.append("=" * 56)
    out.append(f"Starting station : {query['start']}")
    out.append(f"Ending station   : {query['end']}")
    out.append(f"Query mode       : {query['mode']}")
    out.append("")
    out.append("Station sequence (end to start):")
    for name in info["path"]:
        out.append(f"  - {name}")
    out.append("")
    out.append(f"Total distance   : {format_distance(info['distance_m'])}")
    out.append(f"Lines involved   : {', '.join(info['lines']) or 'none'}")
    out.append(f"Transfers        : {info['transfer_count']}")
    out.append(f"Estimated time   : {info['estimated_time_min']:.1f} min")
    out.append(f"Fare: {info['fare']} yuan")
    out.append("")
    out.append("Route segments:")
    if info["segments"]:
        for seg in info["segments"]:
            out.append(
                f"  [{seg['line']}] {seg['from']} -> {seg['to']} ({seg['stations']} stations)"
            )
    else:
        out.append("  (no travel required)")
    out.append("")
    out.append("Transfer stations:")
    if info["transfer_stations"]:
        for tr in info["transfer_stations"]:
            out.append(f"  * {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
    else:
        out.append("  (none)")
    return "\n".join(out)


def format_json(info):
    """Render route information as a JSON document."""
    return json.dumps(info, ensure_ascii=False, indent=2)
