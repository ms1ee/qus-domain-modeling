"""Path visualization and export: console text, JSON, and summary generation."""

import json

MODE_LABELS = {
    "shortest_distance": "Shortest distance",
    "least_transfer": "Minimum transfers",
    "comprehensive": "Comprehensive optimal",
}


def format_distance(distance_m) -> str:
    """Format a distance: meters for short distances, kilometers for long ones."""
    meters = float(distance_m)
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def summarize(result) -> dict:
    """Extract key figures from a query result."""
    return {
        "total_distance_km": result["distance_km"],
        "total_fare": result["fare"],
        "transfers": result["transfer_count"],
        "estimated_time_min": result["estimated_time_min"],
    }


def format_text(result) -> str:
    """Render a query result as human-readable console text."""
    query = result["query"]
    path = result["path"]
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"From: {query['start']}    To: {query['end']}")
    out.append(f"Mode: {MODE_LABELS.get(query['mode'], query['mode'])}")
    if query["max_transfers"] is not None:
        out.append(f"Max transfers: {query['max_transfers']}")
    if query["line_preference"]:
        out.append(f"Line preference: {query['line_preference']}")
    out.append("-" * 60)

    out.append("Line segments:")
    for segment in result["segments"]:
        stops = len(segment["stations"]) - 1
        out.append(f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
                   f"({stops} stop(s), {format_distance(segment['distance_m'])})")

    out.append("")
    if result["transfers"]:
        out.append("Transfer stations:")
        for transfer in result["transfers"]:
            out.append(f"  {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("Transfers: none (no transfer required)")

    out.append("")
    out.append(f"Station sequence ({len(path)} stations):")
    for index, name in enumerate(path, start=1):
        out.append(f"  {index:>3}. {name}")

    out.append("")
    out.append("-" * 60)
    out.append(f"Total distance: {format_distance(result['distance_m'])}")
    out.append(f"Transfers: {result['transfer_count']}")
    out.append(f"Lines involved: {', '.join(result['lines']) if result['lines'] else 'none'}")
    out.append(f"Estimated time: {result['estimated_time_min']:.1f} min")
    out.append(f"Fare: {result['fare']} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(result) -> str:
    """Render a query result as a JSON document for programmatic use."""
    document = {
        "query": result["query"],
        "path": result["path"],
        "distance_m": result["distance_m"],
        "distance_km": result["distance_km"],
        "fare": result["fare"],
        "estimated_time_min": result["estimated_time_min"],
        "transfer_count": result["transfer_count"],
        "lines": result["lines"],
        "segments": result["segments"],
        "transfers": result["transfers"],
        "summary": summarize(result),
    }
    return json.dumps(document, ensure_ascii=False, indent=2)
