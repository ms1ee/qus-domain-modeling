"""Path visualization and report export.

Renders a RouteResult as console text or as structured JSON, and writes
reports to an output file.
"""

import json
from dataclasses import dataclass
from typing import Optional


@dataclass
class LineSegment:
    """A continuous run of stations on one line."""

    line: str
    from_station: str
    to_station: str
    distance_m: float


@dataclass
class Report:
    """A rendered report.

    Attributes:
        format: 'text' or 'json'.
        content: rendered report text.
        output_file: destination file path, or None.
    """

    format: str
    content: str
    output_file: Optional[str] = None

    def save(self, path=None):
        """Append the report to ``path`` (or to ``output_file`` if path is None)."""
        target = path or self.output_file
        if not target:
            raise ValueError("No output file specified")
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(self.content + "\n\n")
        return target


def format_distance(distance_m):
    """Meters for short distances, kilometers (with meters in brackets) for long ones."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:.0f} m)"


def build_segments(route):
    """Group the route's edges into line segments."""
    segments = []
    edges = route.edges
    if not edges:
        return segments
    names = route.station_names
    start_index = 0
    distance = 0.0
    for index, edge in enumerate(edges):
        distance += edge.weight
        is_last = index == len(edges) - 1
        if is_last or edges[index + 1].line != edge.line:
            segments.append(LineSegment(edge.line, names[start_index], names[index + 1], distance))
            start_index = index + 1
            distance = 0.0
    return segments


def build_summary(route):
    """Return key figures of a route as a dictionary."""
    return {
        "total_distance_m": round(route.total_distance_m, 1),
        "total_distance_km": round(route.total_distance_m / 1000.0, 3),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_min": route.estimated_time_min,
        "lines": list(route.lines),
    }


def render_text(route):
    """Render the route as console-formatted text."""
    query = route.query
    separator = "=" * 60
    out = [
        separator,
        f"Route: {query.start_station} -> {query.end_station}",
        f"Query mode: {query.mode}",
        "-" * 60,
        f"Stations passed ({len(route.station_names)}):",
    ]
    for index, name in enumerate(route.station_names, 1):
        marker = " (transfer)" if index - 1 < len(route.station_names) and _is_transfer(route, index - 1) else ""
        out.append(f"  {index:>3}. {name}{marker}")

    out.append("Line segments:")
    for segment in build_segments(route):
        out.append(
            f"  {segment.line}: {segment.from_station} -> {segment.to_station} "
            f"({format_distance(segment.distance_m)})"
        )

    out.append("Transfers:")
    if route.transfers:
        for transfer in route.transfers:
            out.append(
                f"  {transfer.station_name}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        out.append("  None (no transfer required)")

    out.append(f"Lines involved: {', '.join(route.lines)}")
    out.append(f"Total distance: {format_distance(route.total_distance_m)}")
    out.append(f"Number of transfers: {route.transfer_count}")
    out.append(f"Estimated travel time: {route.estimated_time_min:.1f} min")
    out.append(f"Fare: {route.fare_yuan} yuan")
    out.append(separator)
    return "\n".join(out)


def _is_transfer(route, index):
    """Return True if the station at ``index`` of the path is a transfer point."""
    if index <= 0 or index >= len(route.edges):
        return False
    return route.edges[index - 1].line != route.edges[index].line


def render_json(route):
    """Render the route as a JSON document for programmatic use."""
    query = route.query
    payload = {
        "query": {
            "start_station": query.start_station,
            "end_station": query.end_station,
            "mode": query.mode,
            "max_transfers": query.max_transfers,
            "line_preference": list(query.line_preference),
        },
        "path": list(route.station_names),
        "distance_m": round(route.total_distance_m, 1),
        "distance_km": round(route.total_distance_m / 1000.0, 3),
        "fare_yuan": route.fare_yuan,
        "estimated_time_min": route.estimated_time_min,
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": [
            {"station": t.station_name, "from_line": t.from_line, "to_line": t.to_line}
            for t in route.transfers
        ],
        "segments": [
            {
                "line": s.line,
                "from_station": s.from_station,
                "to_station": s.to_station,
                "distance_m": round(s.distance_m, 1),
            }
            for s in build_segments(route)
        ],
        "summary": build_summary(route),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_report(route, fmt="text", output_file=None):
    """Create a Report in the requested format ('text' or 'json')."""
    if fmt == "json":
        content = render_json(route)
    elif fmt == "text":
        content = render_text(route)
    else:
        raise ValueError(f"Unsupported output format '{fmt}'")
    return Report(format=fmt, content=content, output_file=output_file)
