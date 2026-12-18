"""
Path visualization, summary generation and report export.

Builds a summary dictionary from a computed route and renders it either as
console-formatted text or as JSON. Summaries can also be written to a file.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def _segment(names, edges, start, end):
    """Build a line segment covering edges[start:end] (nodes start..end)."""
    return {
        "line": edges[start].line,
        "from": names[start],
        "to": names[end],
        "station_count": end - start + 1,
        "stations": names[start:end + 1],
    }


def build_path_summary(network, query, nodes, edges):
    """Create a summary dictionary for a computed route.

    Args:
        network: SubwayNetwork providing station name lookup.
        query: dict with query information (start, end, mode, ...).
        nodes: station numbers from source to target.
        edges: Edge objects traversed along the route.

    Returns:
        dict: Summary containing path, distance, fare, time, transfers, lines.
    """
    names = [network.number_to_station[n] for n in nodes]
    total_m = sum(edge.distance for edge in edges)

    lines = []
    transfers = []
    segments = []
    seg_start = 0
    for i, edge in enumerate(edges):
        if edge.line not in lines:
            lines.append(edge.line)
        if i > 0 and edge.line != edges[i - 1].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edge.line,
            })
            segments.append(_segment(names, edges, seg_start, i))
            seg_start = i
    if edges:
        segments.append(_segment(names, edges, seg_start, len(edges)))

    transfer_count = len(transfers)
    fare = Sum_money(total_m)
    estimated = calculate_estimated_time(total_m, transfer_count)

    return {
        "query": dict(query),
        "path": names,
        "distance_m": total_m,
        "distance_km": round(total_m / 1000.0, 2),
        "fare": fare,
        "estimated_time_min": round(estimated, 1),
        "transfer_count": transfer_count,
        "transfers": transfers,
        "lines": lines,
        "segments": segments,
    }


def _opt(value):
    return "none" if value is None else str(value)


def format_text(summary):
    """Render a summary as console-formatted text."""
    query = summary["query"]
    path = summary["path"]
    out = []
    out.append("=" * 60)
    out.append(f"Route: {query['start']} -> {query['end']}")
    out.append(f"Mode: {query['mode']}   Max transfers: {_opt(query.get('max_transfers'))}"
               f"   Line preference: {_opt(query.get('line_preference'))}")
    out.append("-" * 60)
    out.append(f"Stations ({len(path)}):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("Line segments:")
    if summary["segments"]:
        for seg in summary["segments"]:
            out.append(f"  [{seg['line']}] {seg['from']} -> {seg['to']} "
                       f"({seg['station_count']} stations)")
    else:
        out.append("  (no travel required)")
    out.append(f"Transfers: {summary['transfer_count']}")
    for item in summary["transfers"]:
        out.append(f"  * {item['station']}: {item['from_line']} -> {item['to_line']}")
    out.append(f"Lines involved: {', '.join(summary['lines']) or '-'}")
    out.append("-" * 60)
    out.append(f"Total distance: {summary['distance_m']} m ({summary['distance_km']:.2f} km)")
    out.append(f"Estimated time: {summary['estimated_time_min']:.1f} min")
    out.append(f"Fare: {summary['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(summary):
    """Render a summary as a JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)


def render(summary, fmt="text"):
    """Render a summary in the requested format ('text' or 'json')."""
    if fmt == "json":
        return format_json(summary)
    if fmt == "text":
        return format_text(summary)
    raise ValueError(f"unsupported output format '{fmt}'")


def write_output(path, summaries, fmt="text"):
    """Write all collected summaries to ``path`` in the requested format.

    The file is rewritten on each call so that it always contains a complete
    and valid document (a JSON array for ``json``, text blocks for ``text``).

    Raises:
        OSError: If the file cannot be written.
    """
    if fmt == "json":
        content = json.dumps(summaries, ensure_ascii=False, indent=2) + "\n"
    elif fmt == "text":
        content = "\n\n".join(format_text(s) for s in summaries) + "\n"
    else:
        raise ValueError(f"unsupported output format '{fmt}'")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
