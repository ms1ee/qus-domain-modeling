"""Path visualization, summaries and report export in text and JSON formats."""
import json
import os

REPORT_FORMATS = ("text", "json")
JSON_INDENT = 2


def build_summary(result):
    """Extract the key figures of a route as a dict."""
    return {
        "total_distance_km": round(result.distance_km, 2),
        "fare_yuan": result.fare,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time_min,
    }


def format_text(result):
    """Render a route as console-friendly text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Query")
    out.append("=" * 60)
    out.append(f"Query: {result.start} -> {result.end}")
    out.append(f"Mode: {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers: {result.max_transfers}")
    if result.line_preference:
        out.append("Line preference: " + ", ".join(result.line_preference))
    out.append("")

    out.append(f"Station sequence ({len(result.stations)} stations):")
    for index, name in enumerate(result.stations, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Line segments:")
    for segment in result.segments:
        out.append(
            f"  [{segment['line']}] {segment['from']} -> {segment['to']} "
            f"({segment['station_count']} stations, {segment['distance_m'] / 1000.0:.2f} km)"
        )
    out.append("")

    if result.transfer_stations:
        out.append(f"Transfer stations ({len(result.transfer_stations)}):")
        for transfer in result.transfer_stations:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("Transfer stations: none")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")

    out.append(f"Total distance: {result.distance_m:.0f} m ({result.distance_km:.2f} km)")
    out.append(f"Transfer count: {result.transfer_count}")
    out.append(f"Estimated time: {result.estimated_time_min:.1f} min")
    out.append(f"Fare: {result.fare} yuan")
    return "\n".join(out)


def build_json_payload(result):
    """Return the structured representation of a route."""
    return {
        "query": {
            "start": result.start,
            "end": result.end,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": list(result.line_preference),
        },
        "path": {
            "stations": list(result.stations),
            "segments": [dict(segment) for segment in result.segments],
            "transfer_stations": [dict(item) for item in result.transfer_stations],
        },
        "distance": {
            "meters": round(result.distance_m, 2),
            "kilometers": round(result.distance_km, 3),
        },
        "fare": {"amount": result.fare, "currency": "yuan"},
        "estimated_time_minutes": result.estimated_time_min,
        "transfer_count": result.transfer_count,
        "lines": list(result.lines),
        "summary": build_summary(result),
    }


def format_json(result):
    """Render a route as a JSON document."""
    return json.dumps(build_json_payload(result), ensure_ascii=False, indent=JSON_INDENT)


def render(result, fmt="text"):
    """Render a route in the requested format ('text' or 'json')."""
    if fmt == "text":
        return format_text(result)
    if fmt == "json":
        return format_json(result)
    raise ValueError(f"Unsupported output format '{fmt}'")


def write_report(path, content):
    """Write rendered report content to a UTF-8 file, creating folders as needed.

    Raises:
        OSError: if the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
