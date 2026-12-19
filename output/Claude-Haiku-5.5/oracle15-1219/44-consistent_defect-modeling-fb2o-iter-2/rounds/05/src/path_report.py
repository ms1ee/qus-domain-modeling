"""Path visualization, summary generation and report export."""

from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time


@dataclass
class RouteSegment:
    """A run of consecutive stations travelled on one line."""

    line: str
    start: str
    end: str
    distance: float
    stop_count: int


@dataclass
class TransferInfo:
    """A transfer between two lines at a station."""

    station: str
    from_line: str
    to_line: str

    @property
    def lines(self):
        """All line names involved in this transfer."""
        return [self.from_line, self.to_line]


@dataclass
class Route:
    """A computed route with its visual and statistical details."""

    stations: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    total_distance: float = 0.0
    transfer_count: int = 0


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance: float
    total_fare: int
    transfer_count: int
    estimated_time: float


def build_route(data_manager, numbers, edges):
    """Build a Route from a station-number path and its edges.

    Args:
        data_manager: DataManager used to translate numbers to station names.
        numbers: Station numbers from start to end.
        edges: Edges along the path (len(numbers) - 1 items).

    Returns:
        Route: The route with segments, transfers and totals.
    """
    names = [data_manager.name_of(number) for number in numbers]
    segments = []
    for index, edge in enumerate(edges):
        from_name = names[index]
        to_name = names[index + 1]
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.end = to_name
            segment.distance += edge.distance
            segment.stop_count += 1
        else:
            segments.append(RouteSegment(edge.line, from_name, to_name, edge.distance, 1))

    transfers = []
    for index in range(1, len(segments)):
        previous = segments[index - 1]
        following = segments[index]
        transfers.append(TransferInfo(previous.end, previous.line, following.line))

    lines = []
    for segment in segments:
        if segment.line not in lines:
            lines.append(segment.line)

    total = float(sum(edge.distance for edge in edges))
    return Route(
        stations=names,
        segments=segments,
        transfers=transfers,
        lines=lines,
        total_distance=total,
        transfer_count=len(transfers),
    )


def make_summary(route):
    """Extract the key figures of a route: distance, fare, transfers and time."""
    total_fare = Sum_money(route.total_distance)
    estimated = calculate_estimated_time(route.total_distance, route.transfer_count)
    return PathSummary(
        total_distance=route.total_distance,
        total_fare=total_fare,
        transfer_count=route.transfer_count,
        estimated_time=estimated,
    )


def format_distance(meters):
    """Format a distance: meters for short trips, kilometers (with meters) for long trips."""
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.2f} km ({meters:.0f} m)"


def render_text(query_info, route, summary):
    """Render a human-readable console report.

    Args:
        query_info: dict with query details (start, end, mode, ...).
        route: The Route to render.
        summary: The PathSummary of the route.

    Returns:
        str: The formatted report.
    """
    lines = []
    lines.append("=" * 60)
    lines.append(f"Query: {query_info.get('start')} -> {query_info.get('end')}")
    lines.append(f"Mode: {query_info.get('mode')}")
    lines.append("-" * 60)
    lines.append(f"Station sequence ({len(route.stations)} stations):")
    lines.append("  " + " -> ".join(route.stations))
    lines.append("")
    lines.append("Line segments:")
    for index, segment in enumerate(route.segments, start=1):
        lines.append(
            f"  {index}. [{segment.line}] {segment.start} -> {segment.end} "
            f"({segment.stop_count} stops, {format_distance(segment.distance)})"
        )
    lines.append("")
    lines.append("Transfers:")
    if route.transfers:
        for index, transfer in enumerate(route.transfers, start=1):
            lines.append(
                f"  {index}. {transfer.station}: {transfer.from_line} -> {transfer.to_line}"
            )
    else:
        lines.append("  None (no transfer required)")
    lines.append("")
    lines.append(f"Lines involved: {', '.join(route.lines)}")
    lines.append(f"Total distance: {format_distance(summary.total_distance)}")
    lines.append(f"Transfers: {summary.transfer_count}")
    lines.append(f"Estimated time: {summary.estimated_time:.1f} min")
    lines.append(f"Fare: {summary.total_fare} yuan")
    lines.append("=" * 60)
    return "\n".join(lines)


def build_report_dict(query_info, route, summary):
    """Build the structured (JSON-serializable) report for programmatic use."""
    return {
        "query": dict(query_info),
        "path": list(route.stations),
        "distance_m": round(summary.total_distance, 1),
        "fare": summary.total_fare,
        "estimated_time_min": round(summary.estimated_time, 1),
        "transfer_count": summary.transfer_count,
        "lines": list(route.lines),
        "segments": [
            {
                "line": segment.line,
                "start": segment.start,
                "end": segment.end,
                "stop_count": segment.stop_count,
                "distance_m": round(segment.distance, 1),
            }
            for segment in route.segments
        ],
        "transfers": [
            {
                "station": transfer.station,
                "from_line": transfer.from_line,
                "to_line": transfer.to_line,
            }
            for transfer in route.transfers
        ],
    }
