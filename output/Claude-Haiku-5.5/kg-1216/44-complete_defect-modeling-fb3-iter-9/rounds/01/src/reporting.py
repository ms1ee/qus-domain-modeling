"""Path visualisation, summary generation and report export (text and JSON)."""

import json
from dataclasses import dataclass

from models import Report

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class PathSummary:
    """Key figures extracted from a computed path."""

    total_distance_km: float
    fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


def summarize_path(path):
    """Extract the summary figures (distance in km, fare, transfers, time) from ``path``."""
    return PathSummary(
        total_distance_km=round(path.total_distance_meters / 1000.0, 3),
        fare_yuan=path.fare_yuan,
        transfer_count=path.transfer_count,
        estimated_time_minutes=path.estimated_time_minutes,
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips (both shown)."""
    if meters < 1000:
        return f"{meters:.0f} meters ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} meters)"


def route_segments(path):
    """Group consecutive stations by the line they are travelled on.

    Returns:
        A list of ``(line_name, [station_names])`` tuples in travel order.
    """
    names = path.station_sequence
    edges = path.edges
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    current = [names[0]]
    for index, edge in enumerate(edges):
        current.append(names[index + 1])
        if index + 1 < len(edges) and edges[index + 1].line != current_line:
            segments.append((current_line, current))
            current_line = edges[index + 1].line
            current = [names[index + 1]]
    segments.append((current_line, current))
    return segments


class ReportGenerator:
    """Generates reports for a query/path pair in the supported formats."""

    def __init__(self):
        self.supported_formats = list(SUPPORTED_FORMATS)

    def generate(self, query, path, fmt="text"):
        """Return a Report in format ``fmt`` ("text" or "json").

        Raises:
            ValueError: if the format is not supported.
        """
        if fmt == "text":
            content = self._render_text(query, path)
        elif fmt == "json":
            content = self._render_json(query, path)
        else:
            raise ValueError(f"unsupported format '{fmt}'")
        return Report(format=fmt, content=content)

    def _render_text(self, query, path):
        """Render the console-formatted text report."""
        summary = summarize_path(path)
        out = []
        out.append("=" * 60)
        out.append("Beijing Subway Fare Query Result")
        out.append("=" * 60)
        out.append(f"Start station : {query.start_station}")
        out.append(f"End station   : {query.end_station}")
        out.append(f"Mode          : {query.mode}")
        if query.max_transfers is not None:
            out.append(f"Max transfers : {query.max_transfers}")
        if query.line_preference:
            out.append(f"Preferred line: {query.line_preference}")
        out.append("")
        out.append(f"Route ({len(path.station_sequence)} stations):")
        for index, name in enumerate(path.station_sequence, start=1):
            out.append(f"  {index:>3}. {name}")
        out.append("")
        out.append("Line segments:")
        for line, stations in route_segments(path):
            out.append(f"  [{line}] " + " -> ".join(stations))
        out.append("")
        out.append("Transfers:")
        if not path.transfers:
            out.append("  None (direct trip)")
        else:
            for transfer in path.transfers:
                out.append(
                    f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
                )
        out.append("")
        out.append(f"Total distance      : {format_distance(path.total_distance_meters)}")
        out.append(f"Transfers required  : {summary.transfer_count}")
        out.append(f"Estimated travel    : {summary.estimated_time_minutes:.1f} minutes")
        out.append(f"Lines involved      : {', '.join(path.lines)}")
        out.append(f"Fare: {summary.fare_yuan} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    def _render_json(self, query, path):
        """Render the structured JSON report."""
        summary = summarize_path(path)
        payload = {
            "query": {
                "start_station": query.start_station,
                "end_station": query.end_station,
                "mode": query.mode,
                "max_transfers": query.max_transfers,
                "line_preference": query.line_preference,
            },
            "path": list(path.station_sequence),
            "distance": {
                "meters": round(path.total_distance_meters, 2),
                "kilometers": summary.total_distance_km,
            },
            "fare_yuan": summary.fare_yuan,
            "estimated_time_minutes": summary.estimated_time_minutes,
            "transfer_count": summary.transfer_count,
            "transfers": [
                {
                    "station": transfer.station_name,
                    "from_line": transfer.from_line,
                    "to_line": transfer.to_line,
                }
                for transfer in path.transfers
            ],
            "lines": list(path.lines),
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
