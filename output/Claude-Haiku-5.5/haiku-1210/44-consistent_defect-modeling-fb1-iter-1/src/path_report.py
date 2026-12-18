"""
Path visualisation, summary generation and report export.

``build_route_summary`` extracts key information (stations, distance,
fare, transfers, estimated time, lines) from a computed route.
``format_text`` and ``format_json`` render the summary for the console or
for programmatic use.
"""

import json

try:
    from .fare_calculator import Sum_money, calculate_estimated_time
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from fare_calculator import Sum_money, calculate_estimated_time


def format_distance(distance_m):
    """Format a distance using meters for short and kilometers for long distances."""
    if distance_m < 1000:
        return f"{distance_m:.0f} m"
    return f"{distance_m / 1000:.2f} km ({distance_m:.0f} m)"


class RouteSummary:
    """Structured summary of a computed route."""

    def __init__(self, start, end, config, stations, total_distance_m, fare,
                 transfer_count, estimated_time_minutes, lines, transfers, segments):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.line_preference = list(config.preferred_lines)
        self.stations = stations                # travel order: start -> end
        self.total_distance_m = total_distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time_minutes = estimated_time_minutes
        self.lines = lines
        self.transfers = transfers
        self.segments = segments

    def to_dict(self):
        """Return a JSON-serialisable dictionary of the summary."""
        return {
            "query": {
                "start": self.start,
                "end": self.end,
                "mode": self.mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.line_preference,
            },
            "path": list(self.stations),
            "distance": {
                "meters": round(self.total_distance_m, 2),
                "kilometers": round(self.total_distance_m / 1000.0, 3),
            },
            "fare": self.fare,
            "estimated_time_minutes": round(self.estimated_time_minutes, 2),
            "transfer_count": self.transfer_count,
            "lines": list(self.lines),
            "transfers": [dict(t) for t in self.transfers],
            "segments": [
                {
                    "line": seg["line"],
                    "stations": list(seg["stations"]),
                    "distance_m": round(seg["distance_m"], 2),
                }
                for seg in self.segments
            ],
        }


def build_route_summary(network, start, end, config, numbers, edges):
    """Create a ``RouteSummary`` from a computed route.

    Args:
        network: The ``SubwayNetwork`` the route belongs to.
        start: Official start station name.
        end: Official end station name.
        config: The ``PathfindingConfig`` used for the query.
        numbers: Station numbers along the path as returned by
            ``ShortestPath.path_with_edges`` (end -> start order).
        edges: Edges along the path as returned by ``path_with_edges``
            (end -> start order).
    """
    # Convert the backtracked path into travel order (start -> end).
    numbers = list(reversed(numbers))
    edges = list(reversed(edges))

    names = [network.name_of(n) for n in numbers]
    total_distance = sum(edge.distance for edge in edges)

    transfers = []
    segments = []
    for i, edge in enumerate(edges):
        if not segments or edge.line != segments[-1]["line"]:
            if segments:
                transfers.append({
                    "station": names[i],
                    "from_line": segments[-1]["line"],
                    "to_line": edge.line,
                })
            segments.append({"line": edge.line, "stations": [names[i]], "distance_m": 0.0})
        segments[-1]["stations"].append(names[i + 1])
        segments[-1]["distance_m"] += edge.distance

    lines = []
    for seg in segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])

    transfer_count = len(transfers)
    fare = Sum_money(total_distance)
    estimated_time = calculate_estimated_time(total_distance, transfer_count)

    return RouteSummary(
        start=start,
        end=end,
        config=config,
        stations=names,
        total_distance_m=total_distance,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_minutes=estimated_time,
        lines=lines,
        transfers=transfers,
        segments=segments,
    )


def format_text(summary):
    """Render the summary as console-formatted text."""
    out = []
    out.append("=" * 60)
    out.append("Beijing Subway Route")
    out.append("-" * 60)
    out.append(f"From: {summary.start}")
    out.append(f"To:   {summary.end}")
    out.append(f"Mode: {summary.mode}")
    max_text = "unlimited" if summary.max_transfers is None else str(summary.max_transfers)
    out.append(f"Max transfers: {max_text}")
    if summary.line_preference:
        out.append("Line preference: " + ", ".join(summary.line_preference))
    out.append("-" * 60)

    out.append("Station sequence (end -> start): " + " <- ".join(reversed(summary.stations)))
    out.append("")
    out.append("Route details:")
    for index, seg in enumerate(summary.segments, 1):
        stops = len(seg["stations"]) - 1
        out.append(
            f"  {index}. [{seg['line']}] {seg['stations'][0]} -> {seg['stations'][-1]} "
            f"({stops} stop(s), {format_distance(seg['distance_m'])})"
        )

    out.append("")
    if summary.transfers:
        out.append("Transfer stations:")
        for transfer in summary.transfers:
            out.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")
    else:
        out.append("Transfer stations: none (no transfer required)")

    out.append("")
    out.append(f"Total distance: {format_distance(summary.total_distance_m)}")
    out.append(f"Number of transfers: {summary.transfer_count}")
    out.append(f"Estimated time: {summary.estimated_time_minutes:.0f} minutes")
    out.append("Lines involved: " + ", ".join(summary.lines))
    out.append(f"Fare: {summary.fare} yuan")
    out.append("=" * 60)
    return "\n".join(out)


def format_json(summary):
    """Render the summary as a JSON document."""
    return json.dumps(summary.to_dict(), ensure_ascii=False, indent=2)
