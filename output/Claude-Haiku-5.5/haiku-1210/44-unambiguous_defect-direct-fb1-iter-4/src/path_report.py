"""Path visualization, summary generation, and report formatting."""

from fare_calculator import Sum_money, calculate_estimated_time


class TransferPoint:
    """A station where the journey changes from one line to another."""

    def __init__(self, station, from_line, to_line):
        self.station = station
        self.from_line = from_line
        self.to_line = to_line

    def to_dict(self):
        return {"station": self.station, "from_line": self.from_line, "to_line": self.to_line}


class LineSegment:
    """A continuous ride on one line."""

    def __init__(self, line, start_station, end_station, stop_count, distance_m):
        self.line = line
        self.start_station = start_station
        self.end_station = end_station
        self.stop_count = stop_count
        self.distance_m = distance_m

    def to_dict(self):
        return {
            "line": self.line,
            "start_station": self.start_station,
            "end_station": self.end_station,
            "stops": self.stop_count,
            "distance_meters": self.distance_m,
        }


class PathSummary:
    """Key information extracted from a computed route."""

    def __init__(self, start, end, mode, stations, distance_m, fare,
                 transfer_count, estimated_time_min, transfers, lines, segments):
        self.start = start
        self.end = end
        self.mode = mode
        self.stations = list(stations)
        self.distance_m = distance_m
        self.fare = fare
        self.transfer_count = transfer_count
        self.estimated_time_min = estimated_time_min
        self.transfers = list(transfers)
        self.lines = list(lines)
        self.segments = list(segments)

    @property
    def distance_km(self):
        """Total distance in kilometers."""
        return self.distance_m / 1000.0

    def to_dict(self, extra_query=None):
        """Return a JSON-serializable dictionary describing the route."""
        query = {"start": self.start, "end": self.end, "mode": self.mode}
        if extra_query:
            query.update(extra_query)
        return {
            "query": query,
            "path": list(self.stations),
            "distance": {
                "meters": self.distance_m,
                "kilometers": round(self.distance_km, 3),
            },
            "fare": self.fare,
            "fare_text": f"Fare: {self.fare} yuan",
            "estimated_time_minutes": self.estimated_time_min,
            "transfer_count": self.transfer_count,
            "transfers": [t.to_dict() for t in self.transfers],
            "lines": list(self.lines),
            "segments": [s.to_dict() for s in self.segments],
        }

    def to_text(self):
        """Return a human-readable console report."""
        out = []
        out.append("=" * 60)
        out.append(f"Route: {self.start} -> {self.end}")
        out.append(f"Query mode: {self.mode}")
        out.append("")
        out.append(f"Station sequence ({len(self.stations)} stations):")
        for index, station in enumerate(self.stations, start=1):
            out.append(f"  {index:>3}. {station}")
        out.append("")
        out.append("Line segments:")
        for index, seg in enumerate(self.segments, start=1):
            out.append(
                f"  {index}. {seg.line or 'Unknown line'}: {seg.start_station} -> {seg.end_station}"
                f" ({seg.stop_count} stops, {seg.distance_m} m)"
            )
        if not self.segments:
            out.append("  (no travel required)")
        out.append("")
        out.append(f"Transfers: {self.transfer_count}")
        if self.transfers:
            out.append("Transfer stations:")
            for point in self.transfers:
                out.append(f"  - {point.station}: {point.from_line} -> {point.to_line}")
        out.append(f"Lines involved: {', '.join(self.lines) if self.lines else 'None'}")
        out.append("")
        out.append(f"Total distance: {self.distance_m} m ({self.distance_km:.2f} km)")
        out.append(f"Estimated time: {self.estimated_time_min:.1f} min")
        out.append(f"Fare: {self.fare} yuan")
        out.append("=" * 60)
        return "\n".join(out)


def build_summary(start, end, mode, station_names, edges):
    """Create a PathSummary from an ordered station list and the edges between them.

    Args:
        start: official starting station name.
        end: official ending station name.
        mode: query mode label.
        station_names: station names from start to end (len(edges) + 1 items).
        edges: Edge objects in traversal order.

    Returns:
        PathSummary with distance, fare, transfers, lines, segments and time.

    Raises:
        ValueError: if the station list and edge list are inconsistent.
    """
    if len(station_names) != len(edges) + 1:
        raise ValueError("station list must contain exactly one more item than the edge list")

    distance_m = sum(edge.distance for edge in edges)
    fare = Sum_money(distance_m)

    transfers = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            transfers.append(TransferPoint(station_names[i + 1], edges[i].line, edges[i + 1].line))
    transfer_count = len(transfers)

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    segments = []
    segment_start = 0
    segment_distance = 0
    for i, edge in enumerate(edges):
        segment_distance += edge.distance
        is_last = i == len(edges) - 1
        if is_last or edges[i + 1].line != edge.line:
            segments.append(LineSegment(
                line=edge.line,
                start_station=station_names[segment_start],
                end_station=station_names[i + 1],
                stop_count=i + 1 - segment_start,
                distance_m=segment_distance,
            ))
            segment_start = i + 1
            segment_distance = 0

    estimated_time = calculate_estimated_time(distance_m, transfer_count)

    return PathSummary(
        start=start,
        end=end,
        mode=mode,
        stations=station_names,
        distance_m=distance_m,
        fare=fare,
        transfer_count=transfer_count,
        estimated_time_min=estimated_time,
        transfers=transfers,
        lines=lines,
        segments=segments,
    )
