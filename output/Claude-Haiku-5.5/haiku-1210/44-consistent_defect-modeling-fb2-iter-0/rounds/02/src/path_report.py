"""Path visualization, summary and report export.

Reports can be rendered as console text or as structured JSON.
Station sequences are listed from the end station back to the start station,
as required by the PRD; segments and transfers are listed in travel order.
"""
import json
from datetime import datetime

from fare_calculator import calculate_estimated_time


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


class PathSummary:
    """Key figures extracted from a computed route.

    Attributes:
        total_distance_m: Total distance in meters.
        total_fare_yuan: Fare in yuan.
        transfer_count: Number of transfers.
        estimated_time_minutes: Estimated travel time in minutes.
    """

    def __init__(self, total_distance_m, total_fare_yuan, transfer_count, estimated_time_minutes):
        self.total_distance_m = total_distance_m
        self.total_fare_yuan = total_fare_yuan
        self.transfer_count = transfer_count
        self.estimated_time_minutes = estimated_time_minutes

    def to_dict(self):
        return {
            "total_distance_meters": self.total_distance_m,
            "total_fare_yuan": self.total_fare_yuan,
            "transfer_count": self.transfer_count,
            "estimated_time_minutes": self.estimated_time_minutes,
        }


def summarize_path(total_distance_m, transfer_count, fare_yuan):
    """Build a ``PathSummary`` from distance, transfers and fare."""
    minutes = calculate_estimated_time(total_distance_m, transfer_count)
    return PathSummary(total_distance_m, fare_yuan, transfer_count, round(minutes, 2))


def build_segments(network, edges_forward):
    """Group consecutive edges that share a line into travel segments."""
    segments = []
    for edge in edges_forward:
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["end"] = network.name_of(edge.dest)
            seg["stops"] += 1
            seg["distance_m"] += edge.distance
        else:
            segments.append({
                "line": edge.line,
                "start": network.name_of(edge.source),
                "end": network.name_of(edge.dest),
                "stops": 1,
                "distance_m": edge.distance,
            })
    return segments


def build_transfers(network, edges_forward):
    """Identify transfer stations, the lines involved, in travel order."""
    transfers = []
    for prev_edge, next_edge in zip(edges_forward, edges_forward[1:]):
        if prev_edge.line != next_edge.line:
            station = network.name_of(next_edge.source)
            involved = network.lines_of(station) or sorted({prev_edge.line, next_edge.line})
            transfers.append({
                "station": station,
                "from_line": prev_edge.line,
                "to_line": next_edge.line,
                "involved_lines": involved,
            })
    return transfers


def build_report(query, network, nodes, edges, fare_yuan):
    """Assemble the structured report dictionary for a computed route.

    Args:
        query: dict describing the query (start, end, mode, ...).
        network: The ``SubwayNetwork`` used for name lookups.
        nodes: Station numbers in travel order (source to target).
        edges: Edges in travel order (source to target).
        fare_yuan: Computed fare in yuan.
    """
    forward_edges = list(edges)
    total = sum(edge.distance for edge in forward_edges)
    transfers = build_transfers(network, forward_edges)
    summary = summarize_path(total, len(transfers), fare_yuan)

    lines_involved = []
    for edge in forward_edges:
        if edge.line not in lines_involved:
            lines_involved.append(edge.line)

    return {
        "query": query,
        "path": [network.name_of(n) for n in reversed(nodes)],
        "stations_passed": len(nodes),
        "distance_meters": total,
        "distance_display": format_distance(total),
        "fare_yuan": fare_yuan,
        "estimated_time_minutes": summary.estimated_time_minutes,
        "transfer_count": summary.transfer_count,
        "transfers": transfers,
        "lines": lines_involved,
        "segments": build_segments(network, forward_edges),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


def render_text(report):
    """Render a report as console-formatted text."""
    q = report["query"]
    rule = "=" * 60
    out = [rule, "Beijing Subway Fare Report", rule]
    out.append(f"From: {q['start_station']}   To: {q['end_station']}")
    out.append(f"Mode: {q['mode']}")
    if q.get("max_transfers") is not None:
        out.append(f"Max transfers: {q['max_transfers']}")
    if q.get("line_preference"):
        out.append("Line preference: " + ", ".join(q["line_preference"]))
    for note in q.get("notes", []):
        out.append(f"Note: {note}")
    out.append("")
    out.append("Station sequence (end to start):")
    out.append("  " + " -> ".join(report["path"]))
    out.append(f"Stations passed: {report['stations_passed']}")
    out.append(f"Total distance: {report['distance_display']}")
    out.append(f"Transfers: {report['transfer_count']}")
    out.append("Lines involved: " + (", ".join(report["lines"]) or "none"))
    out.append(f"Estimated time: {report['estimated_time_minutes']:.1f} minutes")
    out.append("")
    out.append("Line segments (start to end):")
    if report["segments"]:
        for i, seg in enumerate(report["segments"], 1):
            out.append(
                f"  {i}. [{seg['line']}] {seg['start']} -> {seg['end']} "
                f"({seg['stops']} stops, {format_distance(seg['distance_m'])})"
            )
    else:
        out.append("  none")
    out.append("")
    out.append("Transfer stations:")
    if report["transfers"]:
        for t in report["transfers"]:
            out.append(
                f"  - {t['station']}: {t['from_line']} -> {t['to_line']} "
                f"(lines at station: {', '.join(t['involved_lines'])})"
            )
    else:
        out.append("  none")
    out.append("")
    out.append(f"Fare: {report['fare_yuan']} yuan")
    out.append(rule)
    return "\n".join(out)


def render_json(report):
    """Render a report as indented JSON for programmatic use."""
    return json.dumps(report, ensure_ascii=False, indent=2)


class PathReport:
    """A rendered report.

    Attributes:
        format: "text" or "json".
        content: Rendered string.
        generated_at: Creation timestamp.
    """

    def __init__(self, fmt, content):
        if fmt not in ("text", "json"):
            raise ValueError("Unsupported report format: " + str(fmt))
        self.format = fmt
        self.content = content
        self.generated_at = datetime.now()

    @classmethod
    def from_report(cls, report, fmt="text"):
        content = render_json(report) if fmt == "json" else render_text(report)
        return cls(fmt, content)
