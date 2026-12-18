"""Path summary generation and report rendering.

Produces console text and JSON reports, and writes reports to files.
"""

import json
from dataclasses import dataclass

from fare_calculator import Sum_money

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
SUPPORTED_FORMATS = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class PathSummary:
    """Key figures extracted from a computed path."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class PathReport:
    """A rendered report ready for display or export."""

    format: str
    content: str
    output_file: str = None


def summarize_path(path, fare_yuan=None) -> PathSummary:
    """Extract the summary figures of a path.

    Args:
        path: The ``Path`` to summarize.
        fare_yuan: Pre-computed fare; computed from the distance if None.
    """
    if fare_yuan is None:
        fare_yuan = Sum_money(path.total_distance_meters)
    return PathSummary(
        total_distance_km=round(path.total_distance_meters / 1000.0, 3),
        total_fare_yuan=fare_yuan,
        transfer_count=path.transfer_count,
        estimated_time_minutes=round(path.estimated_time_minutes, 2),
    )


def format_distance(meters: float) -> str:
    """Show short distances in meters and long distances in kilometers.

    The other unit is shown in parentheses so both values are available.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.3f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def _line_segments(path):
    """Split the route into consecutive same-line segments.

    Returns a list of ``(line_name, first_station_index, last_station_index)``.
    """
    if not path.edges:
        return []
    segments = []
    current_line = path.edges[0].line
    start = 0
    for index, edge in enumerate(path.edges):
        if edge.line != current_line:
            segments.append((current_line, start, index))
            current_line = edge.line
            start = index
    segments.append((current_line, start, len(path.edges)))
    return segments


def render_text(path, start, end, mode, summary) -> str:
    """Render the path as human-readable console text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Beijing Subway Fare Query Result")
    lines.append("=" * 60)
    lines.append(f"Start:       {start}")
    lines.append(f"Destination: {end}")
    lines.append(f"Mode:        {mode}")
    lines.append("")
    lines.append(f"Route ({len(path.station_names)} stations):")
    for index, name in enumerate(path.station_names, start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append("")
    lines.append("Line segments:")
    for number, (line, first, last) in enumerate(_line_segments(path), start=1):
        lines.append(
            f"  {number}. {line}: {path.station_names[first]} -> {path.station_names[last]} "
            f"({last - first} segment(s))"
        )
    lines.append("")
    if path.transfer_stations:
        lines.append(f"Transfers ({len(path.transfer_stations)}):")
        for transfer in path.transfer_stations:
            lines.append(
                f"  - {transfer.name}: {' -> '.join(transfer.interchange_lines)} "
                f"(lines involved: {', '.join(transfer.interchange_lines)})"
            )
    else:
        lines.append("Transfers: none")
    lines.append("")
    lines.append(f"Total distance:  {format_distance(path.total_distance_meters)}")
    lines.append(f"Transfer count:  {summary.transfer_count}")
    lines.append(f"Estimated time:  {summary.estimated_time_minutes:.2f} minutes")
    lines.append(f"Fare: {summary.total_fare_yuan} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_json(path, start, end, mode, summary) -> str:
    """Render the path as a structured JSON document."""
    payload = {
        "query": {"start": start, "end": end, "mode": mode},
        "path": list(path.station_names),
        "distance": {
            "meters": round(path.total_distance_meters, 2),
            "kilometers": summary.total_distance_km,
        },
        "fare_yuan": summary.total_fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "lines": list(path.lines_used),
        "transfers": [
            {"station": transfer.name, "interchange_lines": list(transfer.interchange_lines)}
            for transfer in path.transfer_stations
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(path, start, end, mode, fmt, fare_yuan=None) -> PathReport:
    """Create a ``PathReport`` in the requested format.

    Raises:
        ValueError: If the format is not supported.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported format '{fmt}'. Use one of: {', '.join(SUPPORTED_FORMATS)}")
    summary = summarize_path(path, fare_yuan)
    if fmt == FORMAT_JSON:
        content = render_json(path, start, end, mode, summary)
    else:
        content = render_text(path, start, end, mode, summary)
    return PathReport(format=fmt, content=content)


def write_report(report, output_file) -> PathReport:
    """Write the report content to ``output_file`` (UTF-8, overwriting)."""
    with open(output_file, "w", encoding="utf-8") as handle:
        handle.write(report.content + "\n")
    report.output_file = output_file
    return report
