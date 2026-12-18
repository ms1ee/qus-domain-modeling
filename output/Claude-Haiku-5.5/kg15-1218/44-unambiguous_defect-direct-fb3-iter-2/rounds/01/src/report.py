"""Path visualisation, summary generation, and export formatting."""

import json

from .fare_calculator import Sum_money, calculate_estimated_time


def build_segments(station_names, edges):
    """Group consecutive edges on the same line into line segments.

    Args:
        station_names: Ordered station names along the path.
        edges: Edges along the path (one fewer than station names).

    Returns:
        list[dict]: Each with keys line, start, end, stations, distance_m.
    """
    segments = []
    for index, edge in enumerate(edges):
        start = station_names[index]
        end = station_names[index + 1]
        if segments and segments[-1]["line"] == edge.line:
            segment = segments[-1]
            segment["end"] = end
            segment["stations"].append(end)
            segment["distance_m"] += edge.weight
        else:
            segments.append(
                {
                    "line": edge.line,
                    "start": start,
                    "end": end,
                    "stations": [start, end],
                    "distance_m": edge.weight,
                }
            )
    return segments


def find_transfers(segments):
    """Identify transfer stations where the travelling line changes."""
    transfers = []
    for previous, following in zip(segments, segments[1:]):
        transfers.append(
            {
                "station": previous["end"],
                "from_line": previous["line"],
                "to_line": following["line"],
            }
        )
    return transfers


def collect_lines(segments):
    """Return the unique line names used, in order of first appearance."""
    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])
    return lines


def build_summary(result):
    """Extract the key figures of a query result.

    Returns:
        dict: distance_km, fare, transfer_count, estimated_time_min, station_count.
    """
    return {
        "distance_km": result["distance_km"],
        "fare": result["fare"],
        "transfer_count": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
        "station_count": len(result["path"]),
    }


def build_result(start, end, config, station_names, edges, transfer_count):
    """Assemble the complete structured result of a path query.

    Raises:
        ValueError, TypeError: Propagated from fare or time calculation.
    """
    distance = int(sum(edge.weight for edge in edges))
    fare = Sum_money(distance)
    estimated_time = calculate_estimated_time(distance, transfer_count)
    segments = build_segments(station_names, edges)
    transfers = find_transfers(segments)

    return {
        "query": {
            "start": start,
            "end": end,
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": list(station_names),
        "distance_m": distance,
        "distance_km": round(distance / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "transfer_stations": transfers,
        "lines": collect_lines(segments),
        "segments": segments,
    }


def format_text(result):
    """Render a query result as human-readable console text."""
    query = result["query"]
    lines = []
    lines.append("=" * 50)
    lines.append("Beijing Subway Route")
    lines.append("=" * 50)
    lines.append(f"From: {query['start']}    To: {query['end']}")
    lines.append(f"Mode: {query['mode']}")
    if query["max_transfers"] is not None:
        lines.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        lines.append(f"Line preference: {', '.join(query['line_preference'])}")

    path = result["path"]
    lines.append(f"Stations ({len(path)}): " + " -> ".join(path))

    lines.append(
        f"Total distance: {result['distance_m']} m ({result['distance_km']:.2f} km)"
    )
    lines.append(f"Transfers: {result['transfer_count']}")
    lines.append(f"Estimated time: {result['estimated_time_min']:.2f} min")
    lines.append("Lines involved: " + (", ".join(result["lines"]) if result["lines"] else "-"))

    lines.append("Line segments:")
    if result["segments"]:
        for segment in result["segments"]:
            stops = len(segment["stations"]) - 1
            lines.append(
                f"  [{segment['line']}] {segment['start']} -> {segment['end']} "
                f"({stops} stops, {segment['distance_m']} m)"
            )
    else:
        lines.append("  (no travel required)")

    lines.append("Transfer stations:")
    if result["transfer_stations"]:
        for transfer in result["transfer_stations"]:
            lines.append(
                f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}"
            )
    else:
        lines.append("  None")

    lines.append(f"Fare: {result['fare']} yuan")
    lines.append("=" * 50)
    return "\n".join(lines)


def format_json(result):
    """Render a query result as a JSON document."""
    payload = dict(result)
    payload["summary"] = build_summary(result)
    return json.dumps(payload, ensure_ascii=False, indent=2)
