"""Path visualization and export.

``PathReport`` turns a computed route into a summary (station sequence,
line segments, transfers, distance, fare, estimated time) and renders it as
console text or as JSON.
"""

import json

from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(meters) -> str:
    """Format a distance: meters for short trips, kilometers for long trips.

    Examples: ``850 m (0.85 km)`` and ``12.35 km (12350 m)``.
    """
    if meters < 1000:
        return f"{meters:.0f} m ({meters / 1000:.2f} km)"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def build_segments(station_names, edges):
    """Group consecutive edges that share a line into segments.

    Returns:
        A list of dicts with keys ``line``, ``stations`` (names in order) and
        ``distance`` (meters travelled on the segment).
    """
    if not edges:
        return []
    segments = []
    current_line = edges[0].line
    start_index = 0
    segment_distance = 0.0
    for i, edge in enumerate(edges):
        if edge.line != current_line:
            segments.append({
                "line": current_line,
                "stations": station_names[start_index:i + 1],
                "distance": segment_distance,
            })
            current_line = edge.line
            start_index = i
            segment_distance = 0.0
        segment_distance += edge.distance
    segments.append({
        "line": current_line,
        "stations": station_names[start_index:len(edges) + 1],
        "distance": segment_distance,
    })
    return segments


def build_transfers(segments):
    """Derive transfer points between consecutive segments."""
    transfers = []
    for k in range(1, len(segments)):
        transfers.append({
            "station": segments[k]["stations"][0],
            "from_line": segments[k - 1]["line"],
            "to_line": segments[k]["line"],
        })
    return transfers


class PathReport:
    """Summary and rendering of a single route query.

    Attributes:
        start: Official starting station name.
        end: Official ending station name.
        mode: Query mode used.
        station_names: Ordered list of station names on the route.
        edges: Ordered list of traversed Edge objects.
        summary: Dictionary with all computed route information.
        content: Last rendered content (set by ``render``).
        format: Last rendered format (set by ``render``).
        output_file: Path the content was last saved to (set by ``save``).
    """

    FORMATS = ("text", "json")

    def __init__(self, start, end, mode, station_names, edges):
        self.start = start
        self.end = end
        self.mode = mode
        self.station_names = list(station_names)
        self.edges = list(edges)
        self.summary = self._build_summary()
        self.content = None
        self.format = None
        self.output_file = None

    def _build_summary(self):
        distance = sum(edge.distance for edge in self.edges)
        segments = build_segments(self.station_names, self.edges)
        transfers = build_transfers(segments)
        transfer_count = len(transfers)
        lines = []
        for seg in segments:
            if seg["line"] not in lines:
                lines.append(seg["line"])
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
        return {
            "query": {"start": self.start, "end": self.end, "mode": self.mode},
            "path": list(self.station_names),
            "distance": {
                "meters": distance,
                "kilometers": round(distance / 1000.0, 2),
                "display": format_distance(distance),
            },
            "fare_yuan": fare,
            "estimated_time_minutes": estimated_time,
            "transfer_count": transfer_count,
            "lines": lines,
            "segments": segments,
            "transfers": transfers,
        }

    def to_text(self) -> str:
        """Render the report as console-formatted text."""
        s = self.summary
        out = [
            "=" * 60,
            f"Route: {s['query']['start']} -> {s['query']['end']}",
            f"Mode: {s['query']['mode']}",
            "-" * 60,
            f"Station sequence ({len(s['path'])} stations):",
        ]
        for index, name in enumerate(s["path"], 1):
            out.append(f"  {index:>3}. {name}")
        out.append("-" * 60)
        out.append("Line segments:")
        if not s["segments"]:
            out.append("  (none)")
        for seg in s["segments"]:
            out.append(f"  [{seg['line']}] {seg['stations'][0]} -> {seg['stations'][-1]} "
                       f"({len(seg['stations'])} stations)")
        if s["transfers"]:
            out.append("Transfers:")
            for tr in s["transfers"]:
                out.append(f"  at {tr['station']}: {tr['from_line']} -> {tr['to_line']}")
        else:
            out.append("Transfers: none")
        out.append("-" * 60)
        out.append(f"Total distance: {s['distance']['display']}")
        out.append(f"Number of transfers: {s['transfer_count']}")
        out.append(f"Lines involved: {', '.join(s['lines']) if s['lines'] else 'none'}")
        out.append(f"Estimated time: {s['estimated_time_minutes']:.2f} minutes")
        out.append(f"Fare: {s['fare_yuan']} yuan")
        out.append("=" * 60)
        return "\n".join(out)

    def to_json(self) -> str:
        """Render the report as a JSON document."""
        return json.dumps(self.summary, ensure_ascii=False, indent=2)

    def render(self, fmt="text") -> str:
        """Render the report in the requested format ('text' or 'json')."""
        if fmt == "text":
            content = self.to_text()
        elif fmt == "json":
            content = self.to_json()
        else:
            raise ValueError(f"Unsupported output format '{fmt}'")
        self.content = content
        self.format = fmt
        return content

    def save(self, path, fmt="text"):
        """Render the report and write it to ``path`` (UTF-8).

        Raises:
            OSError: If the file cannot be written.
        """
        content = self.render(fmt)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
        self.output_file = path
        return path
