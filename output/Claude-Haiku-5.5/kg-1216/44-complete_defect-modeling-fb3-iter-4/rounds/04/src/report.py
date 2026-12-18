"""Path visualization and export: console text, JSON, and file output."""

import json
import os
from dataclasses import dataclass

from pathfinding import MODE_SHORTEST_DISTANCE

SHORT_DISTANCE_LIMIT_METERS = 1000.0
SEPARATOR = "=" * 60


def format_distance(meters):
    """Format a distance: meters for short distances, kilometers (plus meters) for long ones."""
    if meters < SHORT_DISTANCE_LIMIT_METERS:
        return "%.0f m" % meters
    return "%.2f km (%.0f m)" % (meters / 1000.0, meters)


def build_query_info(start_station, end_station, config):
    """Collect the query parameters for inclusion in reports."""
    return {
        "start_station": start_station,
        "end_station": end_station,
        "mode": config.mode if config is not None else MODE_SHORTEST_DISTANCE,
        "max_transfers": config.max_transfers if config is not None else None,
        "line_preference": (config.preferred_lines[0] if config and config.preferred_lines else None),
    }


def build_summary(route):
    """Extract the key figures of a route: distance, fare, transfers and time."""
    return {
        "total_distance_km": round(route.total_distance_km, 3),
        "total_distance_meters": round(route.total_distance_meters, 1),
        "fare_yuan": route.fare_yuan,
        "transfer_count": route.transfer_count,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
    }


def to_text(route, query_info):
    """Render a route as console-formatted text."""
    out = [SEPARATOR]
    out.append("Route: %s -> %s" % (route.start_station, route.end_station))
    out.append("Mode: %s" % query_info["mode"])
    max_t = query_info["max_transfers"]
    out.append("Max transfers: %s" % (max_t if max_t is not None else "unlimited"))
    out.append("Line preference: %s" % (query_info["line_preference"] or "none"))
    out.append("-" * 60)
    out.append("Stations (%d): %s" % (len(route.station_sequence), " -> ".join(route.station_sequence)))
    out.append("Total distance: %s" % format_distance(route.total_distance_meters))
    out.append("Transfers: %d" % route.transfer_count)
    out.append("Estimated time: %.0f minutes" % route.estimated_time_minutes)
    out.append("Line segments:")
    for idx, seg in enumerate(route.segments, 1):
        out.append("  %d. %s: %s -> %s (%d stations, %s)" % (
            idx, seg.line, seg.start_station, seg.end_station,
            seg.station_count, format_distance(seg.distance_meters)))
    if route.transfers:
        out.append("Transfer stations:")
        for transfer in route.transfers:
            out.append("  - %s: %s" % (transfer.station_name, " / ".join(transfer.involved_lines)))
    else:
        out.append("Transfer stations: none")
    out.append("Lines involved: %s" % ", ".join(route.lines))
    out.append("Fare: %d yuan" % route.fare_yuan)
    out.append(SEPARATOR)
    return "\n".join(out)


def to_json_dict(route, query_info):
    """Build the structured (JSON-serializable) representation of a route."""
    return {
        "query": query_info,
        "path": list(route.station_sequence),
        "distance_meters": round(route.total_distance_meters, 1),
        "distance_km": round(route.total_distance_km, 3),
        "fare_yuan": route.fare_yuan,
        "estimated_time_minutes": round(route.estimated_time_minutes, 1),
        "transfer_count": route.transfer_count,
        "lines": list(route.lines),
        "transfers": [{"station": t.station_name, "lines": list(t.involved_lines)}
                      for t in route.transfers],
        "segments": [{
            "line": s.line,
            "start_station": s.start_station,
            "end_station": s.end_station,
            "stations": s.station_count,
            "distance_meters": round(s.distance_meters, 1),
        } for s in route.segments],
        "summary": build_summary(route),
    }


def to_json(route, query_info):
    """Render a route as a JSON document string."""
    return json.dumps(to_json_dict(route, query_info), ensure_ascii=False, indent=2)


def render_report(route, query_info, fmt="text"):
    """Render a route in the requested format ('text' or 'json')."""
    if fmt == "json":
        return to_json(route, query_info)
    if fmt == "text":
        return to_text(route, query_info)
    raise ValueError("unsupported output format: %r" % (fmt,))


@dataclass
class PathReport:
    """A rendered report with its format and optional destination file."""

    format: str
    content: str
    output_file: str = None

    def save(self, path=None):
        """Write the report content to the output file (overwrites existing content).

        Args:
            path: Optional override of the output file path.

        Raises:
            ValueError: If no output path is available.
            OSError: If the file cannot be written.
        """
        target = path or self.output_file
        if not target:
            raise ValueError("no output file specified")
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(self.content)
            handle.write("\n")
        return target
