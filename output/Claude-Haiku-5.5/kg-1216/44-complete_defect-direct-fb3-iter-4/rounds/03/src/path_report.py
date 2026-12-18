"""Path visualization, summary generation and report export.

A ``PathSummary`` is built from the station names and edges of a route. It
contains the station sequence, per-line segments, transfer details, total
distance, fare, transfer count and estimated time. The summary can be rendered
as console text, as a JSON document, or appended to a file.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time

SHORT_DISTANCE_LIMIT_M = 1000
REPORT_SEPARATOR = "-" * 60


class PathSummary:
    """Key information about a computed route."""

    def __init__(self, start, end, mode, max_transfers, preferred_lines,
                 station_names, total_distance_m, fare, transfers, lines,
                 segments, estimated_time_min):
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines)
        self.station_names = list(station_names)
        self.total_distance_m = total_distance_m
        self.fare = fare
        self.transfers = list(transfers)
        self.lines = list(lines)
        self.segments = list(segments)
        self.estimated_time_min = estimated_time_min

    @property
    def transfer_count(self):
        """Number of transfers required."""
        return len(self.transfers)

    @property
    def total_distance_km(self):
        """Total distance converted from meters to kilometers."""
        return self.total_distance_m / 1000.0


def build_summary(start, end, station_names, edges, config):
    """Create a ``PathSummary`` from a computed route.

    Args:
        start: Starting station name.
        end: Ending station name.
        station_names: Station names from start to end (inclusive).
        edges: ``Edge`` objects between consecutive stations.
        config: The ``PathfindingConfig`` used for the query.

    Returns:
        A ``PathSummary`` instance.

    Raises:
        FareCalculationError: If the fare cannot be calculated.
    """
    total_distance = sum(edge.distance for edge in edges)

    transfers = []
    for index in range(1, len(edges)):
        previous_line = edges[index - 1].line
        current_line = edges[index].line
        if previous_line != current_line:
            transfers.append({
                "station": station_names[index],
                "from_line": previous_line,
                "to_line": current_line,
            })

    segments = []
    if edges:
        segment_start = 0
        for index in range(1, len(edges) + 1):
            if index == len(edges) or edges[index].line != edges[index - 1].line:
                segments.append({
                    "line": edges[segment_start].line,
                    "from": station_names[segment_start],
                    "to": station_names[index],
                    "stop_count": index - segment_start + 1,
                })
                segment_start = index

    lines = []
    for segment in segments:
        if segment["line"] not in lines:
            lines.append(segment["line"])

    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, len(transfers))

    return PathSummary(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=config.preferred_lines,
        station_names=station_names,
        total_distance_m=total_distance,
        fare=fare,
        transfers=transfers,
        lines=lines,
        segments=segments,
        estimated_time_min=estimated_time,
    )


def format_distance(meters):
    """Show short distances in meters and long distances in kilometers too."""
    if meters < SHORT_DISTANCE_LIMIT_M:
        return f"{meters:.0f} m"
    return f"{meters / 1000.0:.2f} km ({meters:.0f} m)"


def format_text(summary):
    """Render the summary as console-friendly text."""
    preference = ", ".join(summary.preferred_lines) if summary.preferred_lines else "none"
    max_transfers = "unlimited" if summary.max_transfers is None else str(summary.max_transfers)
    lines = [
        "=" * 60,
        f"Subway fare query: {summary.start} -> {summary.end}",
        f"Mode: {summary.mode} | Max transfers: {max_transfers} | Line preference: {preference}",
        "=" * 60,
        "Route details:",
    ]
    if not summary.segments:
        lines.append("  (no travel required)")
    for index, segment in enumerate(summary.segments, start=1):
        if index > 1:
            previous = summary.segments[index - 2]["line"]
            lines.append(f"  -- transfer at {segment['from']} ({previous} -> {segment['line']}) --")
        lines.append(
            f"  {index}. {segment['line']}: {segment['from']} -> {segment['to']} "
            f"({segment['stop_count']} stations)"
        )
    lines.append("")
    lines.append(f"Complete station sequence ({len(summary.station_names)} stations):")
    lines.append("  " + " -> ".join(summary.station_names))
    lines.append("")
    lines.append(f"Total distance: {format_distance(summary.total_distance_m)}")
    if summary.transfers:
        details = "; ".join(
            f"{t['station']} ({t['from_line']} -> {t['to_line']})" for t in summary.transfers
        )
        lines.append(f"Transfers: {summary.transfer_count} at {details}")
    else:
        lines.append("Transfers: 0")
    lines.append(f"Lines involved: {', '.join(summary.lines) if summary.lines else 'none'}")
    lines.append(f"Estimated time: {summary.estimated_time_min:.1f} min")
    lines.append(f"Fare: {summary.fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def to_dict(summary):
    """Return a JSON-serialisable dict describing the summary."""
    return {
        "query": {
            "start": summary.start,
            "end": summary.end,
            "mode": summary.mode,
            "max_transfers": summary.max_transfers,
            "line_preference": summary.preferred_lines or None,
        },
        "path": list(summary.station_names),
        "distance_m": summary.total_distance_m,
        "distance_km": round(summary.total_distance_km, 2),
        "fare": summary.fare,
        "estimated_time_min": summary.estimated_time_min,
        "transfer_count": summary.transfer_count,
        "transfers": [dict(t) for t in summary.transfers],
        "lines": list(summary.lines),
        "segments": [dict(s) for s in summary.segments],
    }


def render(summary, output_format="text", indent=2):
    """Render a summary as ``text`` or ``json``."""
    if output_format == "json":
        return json.dumps(to_dict(summary), ensure_ascii=False, indent=indent)
    return format_text(summary)


def export_report(summary, output_file, output_format="text"):
    """Append a rendered report to ``output_file``.

    JSON reports are written one object per line (JSON Lines) so that several
    queries can share a file; text reports are separated by a divider line.

    Raises:
        OSError: If the file cannot be written.
    """
    if output_format == "json":
        block = json.dumps(to_dict(summary), ensure_ascii=False) + "\n"
    else:
        block = format_text(summary) + "\n" + REPORT_SEPARATOR + "\n"
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(block)
