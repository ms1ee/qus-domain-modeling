"""
Path visualization and report export.

Produces console-formatted text and structured JSON reports, computes the
path summary (distance, fare, transfers, estimated time) and writes reports
to files.
"""

import json
import os

from fare_calculator import Sum_money, calculate_estimated_time
from models import PathReport, PathSummary

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)

# Distances below this value are shown in meters only.
SHORT_DISTANCE_LIMIT_METERS = 1000.0

_SEPARATOR = "-" * 60
_HEADER = "=" * 60


def format_distance(meters):
    """
    Format a distance for display.

    Short distances are shown in meters; long distances in both meters and kilometers.
    """
    meters = float(meters)
    if meters < SHORT_DISTANCE_LIMIT_METERS:
        return f"{meters:.0f} m"
    return f"{meters:.0f} m ({meters / 1000.0:.2f} km)"


def build_summary(route):
    """
    Extract the key figures of a route into a ``PathSummary``.

    Total distance is kept in meters only (integer). The fare is computed with
    ``Sum_money`` and the estimated time with ``calculate_estimated_time``.
    """
    distance = route.total_distance_meters
    transfers = route.transfer_count
    return PathSummary(
        total_distance_meters=int(round(distance)),
        total_fare=Sum_money(distance),
        transfer_count=transfers,
        estimated_time_minutes=round(calculate_estimated_time(distance, transfers), 1),
    )


def _end_to_start(route):
    """Station sequence ordered from the end station to the start station."""
    return list(reversed(route.station_sequence))


def render_text(query, route, summary):
    """Render a console-formatted text report."""
    lines = [
        _HEADER,
        "Beijing Subway Fare Report",
        _HEADER,
        f"Query        : {query.raw_input}",
        f"Start        : {query.start_station}",
        f"End          : {query.end_station}",
        f"Mode         : {query.mode}",
    ]
    if query.max_transfers is not None:
        lines.append(f"Max transfers: {query.max_transfers}")
    if query.line_preference:
        lines.append(f"Line pref    : {query.line_preference}")
    lines.append(_SEPARATOR)

    lines.append("Station sequence (end -> start):")
    for index, station in enumerate(_end_to_start(route), start=1):
        lines.append(f"  {index:>3}. {station}")

    lines.append("")
    lines.append("Segments (travel order):")
    if not route.edges:
        lines.append("  (no segments: start and end are the same station)")
    for index, edge in enumerate(route.edges):
        src = route.station_sequence[index]
        dst = route.station_sequence[index + 1]
        lines.append(f"  [{edge.line}] {src} -> {dst}  ({edge.distance:.0f} m)")

    lines.append("")
    if route.transfer_stations:
        lines.append(f"Transfers ({len(route.transfer_stations)}):")
        for station, station_lines in route.transfer_stations:
            lines.append(f"  - Transfer at {station}: {', '.join(station_lines)}")
    else:
        lines.append("Transfers: none")
    lines.append(f"Lines involved: {', '.join(route.lines_used) if route.lines_used else 'none'}")

    lines.append(_SEPARATOR)
    lines.append(f"Total distance : {format_distance(summary.total_distance_meters)}")
    lines.append(f"Transfer count : {summary.transfer_count}")
    lines.append(f"Estimated time : {summary.estimated_time_minutes:.1f} min")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append(_HEADER)
    return "\n".join(lines)


def render_json(query, route, summary):
    """Render a structured JSON report for programmatic integration."""
    payload = {
        "query": {
            "raw_input": query.raw_input,
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": query.line_preference,
        },
        "path": {
            "order": "end_to_start",
            "stations": _end_to_start(route),
            "station_count": len(route.station_sequence),
        },
        "segments": [
            {
                "line": edge.line,
                "from": route.station_sequence[index],
                "to": route.station_sequence[index + 1],
                "distance_meters": round(edge.distance, 2),
            }
            for index, edge in enumerate(route.edges)
        ],
        "distance_meters": summary.total_distance_meters,
        "fare": {"amount": summary.total_fare, "currency": "CNY"},
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfer_stations": [
            {"station": station, "lines": station_lines}
            for station, station_lines in route.transfer_stations
        ],
        "lines_involved": list(route.lines_used),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def generate_report(query, route, fmt=FORMAT_TEXT):
    """
    Generate a path report in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported output format '{fmt}'")
    summary = build_summary(route)
    if fmt == FORMAT_JSON:
        content = render_json(query, route, summary)
    else:
        content = render_text(query, route, summary)
    return PathReport(format=fmt, content=content, output_file=None)


def export_report(report, output_file, append=False):
    """
    Write a report to a file.

    Args:
        report: ``PathReport`` to write.
        output_file: Destination file path (parent directories are created).
        append: If True, append to an existing file instead of overwriting it.

    Returns:
        str: Absolute path of the written file.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(output_file))
    os.makedirs(directory, exist_ok=True)
    mode = "a" if append else "w"
    with open(output_file, mode, encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n" if report.format == FORMAT_TEXT else "\n")
    report.output_file = os.path.abspath(output_file)
    return report.output_file
