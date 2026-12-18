"""Path visualisation and report export (console text and JSON)."""
import json
from dataclasses import dataclass
from typing import Optional

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class PathReport:
    """A rendered report."""

    format: str
    content: str
    output_file: Optional[str] = None


def format_distance(meters):
    """Show short distances in metres and long ones in kilometres (both forms)."""
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def build_segments(result):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    current = None
    for index, edge in enumerate(result.edges):
        from_station = result.station_names[index]
        to_station = result.station_names[index + 1]
        if current is None or current["line"] != edge.line:
            current = {
                "line": edge.line,
                "from_station": from_station,
                "to_station": to_station,
                "distance_m": edge.distance,
                "stations": [from_station, to_station],
            }
            segments.append(current)
        else:
            current["to_station"] = to_station
            current["distance_m"] += edge.distance
            current["stations"].append(to_station)
    return segments


def generate_summary(result):
    """Key figures of a route: distance, fare, transfers and estimated time."""
    return {
        "total_distance_km": round(result.total_distance_km, 2),
        "total_distance_m": result.total_distance_m,
        "fare_yuan": result.fare_yuan,
        "transfer_count": result.transfer_count,
        "estimated_time_minutes": result.estimated_time_minutes,
    }


def format_text(result):
    """Render a human-readable console report."""
    segments = build_segments(result)
    details = result.transfer_details
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Fare Report")
    out.append("=" * 60)
    out.append(f"Query          : {result.start_station} -> {result.end_station}")
    out.append(f"Mode           : {result.mode}")
    if result.max_transfers is not None:
        out.append(f"Max transfers  : {result.max_transfers}")
    if result.line_preference:
        out.append(f"Line preference: {result.line_preference}")
    out.append("")

    out.append("Line segments:")
    for index, segment in enumerate(segments, start=1):
        stops = len(segment["stations"]) - 1
        out.append(f"  {index}. {segment['line']}: {segment['from_station']} -> "
                   f"{segment['to_station']} ({stops} stops, "
                   f"{format_distance(segment['distance_m'])})")
    out.append("")

    out.append(f"Station sequence ({len(result.station_names)} stations):")
    for index, name in enumerate(result.station_names, start=1):
        out.append(f"  {index:>3}. {name}")
    out.append("")

    out.append("Transfers:")
    if details:
        for detail in details:
            out.append(f"  - {detail['station']}: {detail['from_line']} -> {detail['to_line']}")
    else:
        out.append("  None (no transfer required)")
    out.append(f"Lines involved: {', '.join(result.lines)}")
    out.append("")

    out.append(f"Total distance : {format_distance(result.total_distance_m)}")
    out.append(f"Transfer count : {result.transfer_count}")
    out.append(f"Estimated time : {result.estimated_time_minutes:.0f} minutes")
    out.append(f"Fare: {result.fare_yuan} yuan")
    return "\n".join(out)


def build_payload(result):
    """Structured dictionary used for JSON export."""
    return {
        "query": {
            "start_station": result.start_station,
            "end_station": result.end_station,
            "mode": result.mode,
            "max_transfers": result.max_transfers,
            "line_preference": result.line_preference,
        },
        "path": list(result.station_names),
        "distance_m": result.total_distance_m,
        "distance_km": round(result.total_distance_km, 2),
        "fare_yuan": result.fare_yuan,
        "estimated_time_minutes": result.estimated_time_minutes,
        "transfer_count": result.transfer_count,
        "transfers": result.transfer_details,
        "lines": result.lines,
        "segments": build_segments(result),
        "summary": generate_summary(result),
    }


def format_json(result):
    """Render the structured JSON report (indented)."""
    return json.dumps(build_payload(result), ensure_ascii=False, indent=2)


def render_report(result, output_format=FORMAT_TEXT):
    """Render a PathReport in the requested format."""
    if output_format == FORMAT_TEXT:
        content = format_text(result)
    elif output_format == FORMAT_JSON:
        content = format_json(result)
    else:
        raise ValueError(f"unsupported output format '{output_format}'")
    return PathReport(format=output_format, content=content)


def write_report(report, output_file):
    """Append a report to ``output_file``.

    Text reports are appended with a separator. JSON reports are written as
    JSON Lines (one compact JSON object per line) so that repeated queries
    produce a valid stream of records.
    """
    if report.format == FORMAT_JSON:
        body = json.dumps(json.loads(report.content), ensure_ascii=False)
    else:
        body = report.content
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(body)
        handle.write("\n\n" if report.format == FORMAT_TEXT else "\n")
    report.output_file = output_file
    return output_file
